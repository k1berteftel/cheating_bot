import asyncio
import logging
import os
import inspect
import pytz
import datetime
import locale

from aiogram import Bot, Dispatcher
from aiogram_dialog import setup_dialogs
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from database.fill_orders import FillOrders
from utils.fill_worker import run_fill_worker

from middlewares import TransferObjectsMiddleware
from database.build import PostgresBuild
from database.model import Base
from config_data.config import load_config, Config
from handlers.user_handlers import user_router
from dialogs import get_dialogs


timezone = pytz.timezone('Europe/Moscow')
datetime.datetime.now(timezone)

# locale.setlocale(locale.LC_ALL, 'ru_RU')
module_path = inspect.getfile(inspect.currentframe())
module_dir = os.path.realpath(os.path.dirname(module_path))


format = '[{asctime}] #{levelname:8} {filename}:' \
         '{lineno} - {name} - {message}'

logging.basicConfig(
    level=logging.DEBUG,
    format=format,
    style='{'
)


logger = logging.getLogger(__name__)

config: Config = load_config()


async def main():
    database = PostgresBuild(config.db.dns)
    #await database.drop_tables(Base)
    await database.create_tables(Base)
    session = database.session()

    store = FillOrders(session)

    bot = Bot(token=config.bot.token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher()

    # подключаем роутеры
    dp.include_routers(user_router, *get_dialogs())

    # подключаем middleware
    dp.update.middleware(TransferObjectsMiddleware())

    # запуск
    await bot.delete_webhook(drop_pending_updates=True)
    setup_dialogs(dp)
    stop_worker = asyncio.Event()
    worker = asyncio.create_task(run_fill_worker(store, stop_worker, bot))
    logger.info('Bot start polling')
    try:
        await dp.start_polling(bot, _session=session, fill_orders=store, close_bot_session=False)
    except Exception as e:
        logger.exception(e)
    finally:
        stop_worker.set()
        try:
            await asyncio.wait_for(worker, timeout=30)
        except TimeoutError:
            logger.warning('Обработчик очереди не завершился вовремя')
        finally:
            await bot.session.close()
            await database.engine.dispose()
        logger.info('Connection closed')


if __name__ == "__main__":
    asyncio.run(main())