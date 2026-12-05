import asyncio
import logging
from datetime import datetime

from aiogram.exceptions import TelegramForbiddenError, TelegramRetryAfter
from sqlalchemy.exc import SQLAlchemyError

from errors import ApiRequestError, RetryableOrderError, UncertainOrderError
from utils.request_funcs import create_task
from utils.schedulers import FILL_TIMEZONE

logger = logging.getLogger(__name__)
RETRY_DELAYS = (30, 120, 300, 900, 1800)


async def notify_slot_failure(store, bot):
    notice = await store.claim_notice()
    if notice is None:
        return

    scheduled = datetime.fromtimestamp(notice['scheduled_at'], FILL_TIMEZONE)
    outcome = (
        'Сервис не подтвердил создание заявки. Проверьте её в кабинете сервиса.'
        if notice['status'] == 'uncertain'
        else 'Заявка не была создана.'
    )
    text = (
        f"Проблема со слотом {notice['hour'] + 1} из 24\n"
        f"Канал — {notice['channel']}\n"
        f"Время — {scheduled:%d.%m.%Y %H:%M} (МСК)\n"
        f"Подписчиков — {notice['quantity']}\n"
        f"{outcome}"
    )
    if notice['error']:
        text += f"\nПричина — {notice['error']}"

    retry_after = None
    try:
        await bot.send_message(notice['owner'], text, parse_mode=None, request_timeout=15)
    except TelegramRetryAfter as error:
        retry_after = max(1, error.retry_after)
    except TelegramForbiddenError:
        logger.warning('Пользователь %s недоступен для уведомления', notice['owner'])
    except Exception:
        logger.warning('Не удалось уведомить пользователя %s', notice['owner'], exc_info=True)
        retry_after = 60
    await store.complete_notice(notice, retry_after)


async def run_fill_worker(store, stop, bot):
    while not stop.is_set():
        try:
            await notify_slot_failure(store, bot)
            await store.purge_finished()
            slot = await store.claim()
        except SQLAlchemyError:
            logger.exception('Не удалось прочитать очередь заявок')
            await asyncio.sleep(5)
            continue
        if slot is None:
            await asyncio.sleep(2)
            continue

        result = {}
        try:
            result['remote_id'] = await create_task(slot['channel'], slot['service'], slot['quantity'])
            status = 'submitted'
        except RetryableOrderError as error:
            status = 'failed'
            if slot['attempts'] <= len(RETRY_DELAYS):
                status = 'pending'
                result['delay'] = RETRY_DELAYS[slot['attempts'] - 1]
            result['error'] = str(error)
        except UncertainOrderError as error:
            status = 'uncertain'
            result['error'] = str(error)
        except ApiRequestError as error:
            status = 'failed'
            result['error'] = str(error)
        except Exception as error:
            status = 'uncertain'
            result['error'] = type(error).__name__

        logger.info('Заказ %s, слот %s, попытка %s: %s %s',
                    slot['order_id'], slot['hour'] + 1, slot['attempts'],
                    status, result.get('error', ''))
        while True:
            try:
                await store.complete(slot, status, **result)
                break
            except SQLAlchemyError:
                logger.exception('Не удалось сохранить результат отправки')
                await asyncio.sleep(3)
