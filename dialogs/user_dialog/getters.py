import datetime
import logging

from aiogram.types import CallbackQuery, User, Message
from aiogram_dialog import DialogManager, ShowMode
from aiogram_dialog.widgets.kbd import Button, Select, ManagedCalendar
from aiogram_dialog.widgets.input import ManagedTextInput
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from config_data.config import load_config
from states.state_groups import startSG
from utils.request_funcs import get_account_balance
from utils.data_funcs import MIN_FILL_VOLUME
from utils.schedulers import start_fill_process

logger = logging.getLogger(__name__)

config = load_config()


async def cheating_menu_getter(event_from_user: User, dialog_manager: DialogManager, **kwargs):
    try:
        balance = await get_account_balance()
    except Exception:
        logger.warning('Не удалось получить баланс API')
        balance = None
    return {'balance': str(balance) + ' Р' if balance is not None else '<em>Ошибка при сборе ин-фо</em>'}


async def get_channel(msg: Message, widget: ManagedTextInput, dialog_manager: DialogManager, text: str):
    if not text.startswith('https'):
        await msg.delete()
        await msg.answer('Ссылка на телеграмм канал должна начинаться с "https", пожалуйста попробуйте снова')
        return
    dialog_manager.dialog_data['channel'] = text
    await dialog_manager.switch_to(startSG.get_volume)


async def get_volume(msg: Message, widget: ManagedTextInput, dialog_manager: DialogManager, text: str):
    try:
        volume = int(text)
    except Exception:
        await msg.delete()
        await msg.answer('Кол-во человек должно быть числом, пожалуйста попробуйте снова')
        return
    if volume < MIN_FILL_VOLUME:
        await msg.delete()
        await msg.answer(f'Минимальный объём заказа — {MIN_FILL_VOLUME} подписчика. Введите новое значение.')
        return
    dialog_manager.dialog_data['volume'] = volume
    await dialog_manager.switch_to(startSG.get_date)


async def get_date(clb: CallbackQuery, widget: ManagedCalendar, dialog_manager: DialogManager, date: datetime.date):
    dialog_manager.dialog_data['date'] = date.isoformat()
    await dialog_manager.switch_to(startSG.get_time)


async def time_choose(clb: CallbackQuery, widget: Button, dialog_manager: DialogManager):
    time = clb.data.split('_')[0]
    if time == 'morning':
        time = datetime.time(hour=10, minute=00)
    else:
        time = datetime.time(hour=18, minute=00)
    dialog_manager.dialog_data['time'] = time.isoformat()
    await dialog_manager.switch_to(startSG.confirm_task)


async def confirm_task_getter(dialog_manager: DialogManager, **kwargs):
    channel = dialog_manager.dialog_data.get('channel')
    volume = dialog_manager.dialog_data.get('volume')
    date = dialog_manager.dialog_data.get('date')
    time = dialog_manager.dialog_data.get('time')
    return {
        'channel': channel,
        'date': str(date),
        'time': str(time),
        'volume': volume,
    }


async def add_task(clb: CallbackQuery, widget: Button, dialog_manager: DialogManager):
    scheduler: AsyncIOScheduler = dialog_manager.middleware_data.get("scheduler")
    channel = dialog_manager.dialog_data['channel']
    volume = dialog_manager.dialog_data['volume']
    date = datetime.datetime.combine(
        datetime.date.fromisoformat(dialog_manager.dialog_data['date']),
        datetime.time.fromisoformat(dialog_manager.dialog_data['time']),
    )
    if date.replace(tzinfo=scheduler.timezone) <= datetime.datetime.now(scheduler.timezone):
        await clb.answer('Выберите дату и время в будущем', show_alert=True)
        return

    try:
        count = start_fill_process(scheduler, channel, volume, date)
    except Exception:
        logger.exception('Не удалось запланировать заявки')
        await clb.answer('Не удалось запланировать заявки', show_alert=True)
        return

    await clb.message.answer(f'Запланировано заявок: {count}')
    dialog_manager.dialog_data.clear()
    await dialog_manager.switch_to(startSG.start, show_mode=ShowMode.DELETE_AND_SEND)
