from collections import Counter
import datetime
from html import escape
from urllib.parse import urlsplit
from uuid import uuid4
import logging

from aiogram.types import CallbackQuery, User, Message
from aiogram_dialog import DialogManager, ShowMode
from aiogram_dialog.widgets.kbd import Button, Select, ManagedCalendar
from aiogram_dialog.widgets.input import ManagedTextInput

from config_data.config import load_config
from states.state_groups import startSG
from utils.request_funcs import get_account_balance
from utils.data_funcs import MIN_FILL_VOLUME
from utils.schedulers import FILL_TIMEZONE, PastStartError, schedule_fill_order

logger = logging.getLogger(__name__)

config = load_config()

services = {
    297: '160₽',
    397: '500₽'
}


async def cheating_menu_getter(event_from_user: User, dialog_manager: DialogManager, **kwargs):
    try:
        balance = await get_account_balance()
    except Exception:
        logger.warning('Не удалось получить баланс API')
        balance = None
    return {'balance': str(balance) + ' Р' if balance is not None else '<em>Ошибка при сборе ин-фо</em>'}


async def get_channel(msg: Message, widget: ManagedTextInput, dialog_manager: DialogManager, text: str):
    try:
        link = urlsplit(text.strip())
        valid = link.scheme == 'https' and link.hostname in {'t.me', 'telegram.me'} and link.path.strip('/')
    except ValueError:
        valid = False
    if not valid:
        await msg.delete()
        await msg.answer('Введите ссылку на канал Telegram, например https://t.me/channel')
        return
    dialog_manager.dialog_data['channel'] = text.strip()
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
    await dialog_manager.switch_to(startSG.choose_service)


async def service_choose(clb: CallbackQuery, widget: Button, dialog_manager: DialogManager):
    service = int(clb.data.split('_')[0])
    dialog_manager.dialog_data['service'] = service
    dialog_manager.dialog_data['order_id'] = uuid4().hex
    await dialog_manager.switch_to(startSG.confirm_task)


async def confirm_task_getter(dialog_manager: DialogManager, **kwargs):
    channel = dialog_manager.dialog_data.get('channel')
    volume = dialog_manager.dialog_data.get('volume')
    date = dialog_manager.dialog_data.get('date')
    time = dialog_manager.dialog_data.get('time')
    service = dialog_manager.dialog_data.get('service')
    return {
        'channel': escape(channel),
        'date': str(date),
        'time': str(time),
        'service': services.get(service),
        'volume': volume
    }


async def add_task(clb: CallbackQuery, widget: Button, dialog_manager: DialogManager):
    store = dialog_manager.middleware_data['fill_orders']
    data = dialog_manager.dialog_data
    order_id = data.setdefault('order_id', uuid4().hex)
    try:
        count = await schedule_fill_order(
            store,
            order_id=order_id,
            owner=clb.from_user.id,
            channel=data['channel'],
            service=data['service'],
            volume=data['volume'],
            start_date=data['date'],
            start_time=data['time'],
        )
    except PastStartError as error:
        await clb.answer(str(error), show_alert=True)
        return
    except Exception:
        logger.exception('Не удалось сохранить заказ %s', order_id)
        await clb.answer('Не удалось сохранить заказ. Попробуйте ещё раз.', show_alert=True)
        return

    await clb.answer()
    await clb.message.answer(f'Заказ сохранён. Запланировано заявок: {count}')
    dialog_manager.dialog_data.clear()
    await dialog_manager.switch_to(startSG.start, show_mode=ShowMode.DELETE_AND_SEND)


def format_time(timestamp):
    return datetime.datetime.fromtimestamp(timestamp, FILL_TIMEZONE).strftime('%d.%m %H:%M')


async def tasks_menu_getter(event_from_user: User, dialog_manager: DialogManager, **kwargs):
    store = dialog_manager.middleware_data['fill_orders']
    orders = await store.list_orders(event_from_user.id)
    return {
        'items': [
            (f"{format_time(order['starts'])} – {format_time(order['ends'])} · {order['channel']}", order['id'])
            for order in orders
        ],
        'empty': not orders,
    }


async def task_choose(clb: CallbackQuery, widget: Select, dialog_manager: DialogManager, item_id: str):
    dialog_manager.dialog_data['view_order_id'] = item_id
    await dialog_manager.switch_to(startSG.job_menu)


async def job_menu_getter(event_from_user: User, dialog_manager: DialogManager, **kwargs):
    store = dialog_manager.middleware_data['fill_orders']
    slots = await store.detail(event_from_user.id, dialog_manager.dialog_data['view_order_id'])
    if not slots:
        return {'text': 'Заказ не найден', 'can_cancel': False}
    first = slots[0]
    labels = {
        'pending': 'ожидает',
        'sending': 'отправляется',
        'submitted': 'принято сервисом',
        'failed': 'ошибка',
        'uncertain': 'требует проверки',
        'cancelled': 'отменено',
    }
    counts = Counter(slot['status'] for slot in slots)
    summary = ', '.join(f'{label} — {counts[status]}' for status, label in labels.items() if counts[status])
    lines = [
        f"Заказ с {format_time(first['scheduled_at'])} по {format_time(slots[-1]['scheduled_at'])} (МСК)",
        f"Канал — {escape(first['channel'])}",
        f"Услуга — {services.get(first['service'], first['service'])}",
        f"Запрошено — {first['requested']}. Запланировано — {sum(slot['quantity'] for slot in slots)}.",
        summary,
        '',
    ]
    for slot in slots:
        status = labels[slot['status']]
        if slot['remote_id']:
            status += f" #{slot['remote_id']}"
        if slot['error']:
            status += f" ({escape(slot['error'])})"
        lines.append(f"{format_time(slot['scheduled_at'])} — {slot['quantity']} · {status}")
    return {'text': '\n'.join(lines), 'can_cancel': bool(counts['pending'] or counts['sending'])}


async def del_task(clb: CallbackQuery, widget: Button, dialog_manager: DialogManager):
    store = dialog_manager.middleware_data['fill_orders']
    count = await store.cancel(clb.from_user.id, dialog_manager.dialog_data['view_order_id'])
    dialog_manager.dialog_data.pop('view_order_id', None)
    if count:
        await clb.answer(f'Заказ убран из списка. Отменено ожидающих слотов: {count}.', show_alert=True)
    else:
        await clb.answer('Заказ убран из списка.', show_alert=True)
    await dialog_manager.switch_to(startSG.tasks_menu)
