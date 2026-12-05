from aiogram_dialog import Dialog, Window
from aiogram_dialog.widgets.kbd import SwitchTo, Column, Row, Button, Select, Calendar, ScrollingGroup
from aiogram_dialog.widgets.text import Format, Const
from aiogram_dialog.widgets.input import TextInput

from dialogs.user_dialog import getters

from states.state_groups import startSG

user_dialog = Dialog(
    Window(
        Const('Главное меню'),
        Format('Баланс аккаунта: {balance}'),
        Column(
            SwitchTo(Const('Начать накрутку'), id='get_channel_switcher', state=startSG.get_channel),
            SwitchTo(Const('Созданные заказы'), id='deferred_tasks_menu', state=startSG.tasks_menu),
        ),
        getter=getters.cheating_menu_getter,
        state=startSG.start
    ),
    Window(
        Const('Выберите заказ'),
        Const('Активных заказов нет', when='empty'),
        ScrollingGroup(
            Select(
                Format('{item[0]}'),
                id='tasks_menu_builder',
                item_id_getter=lambda x: x[1],
                items='items',
                on_click=getters.task_choose
            ),
            id='orders_pages',
            width=1,
            height=8
        ),
        SwitchTo(Const('Назад'), id='back', state=startSG.start),
        getter=getters.tasks_menu_getter,
        state=startSG.tasks_menu
    ),
    Window(
        Format('{text}'),
        Button(Const('Отменить оставшиеся слоты'), id='del_task', on_click=getters.del_task, when='can_cancel'),
        SwitchTo(Const('Назад'), id='back_tasks_menu', state=startSG.tasks_menu),
        getter=getters.job_menu_getter,
        state=startSG.job_menu
    ),
    Window(
        Const('Введите ссылку на канал'),
        TextInput(
            id='get_channel',
            on_success=getters.get_channel
        ),
        SwitchTo(Const('Назад'), id='back_cheating_menu', state=startSG.start),
        state=startSG.get_channel
    ),
    Window(
        Const('Введите общее кол-во человек для накрутки'),
        TextInput(
            id='get_volume',
            on_success=getters.get_volume
        ),
        SwitchTo(Const('Назад'), id='back_get_channel', state=startSG.get_channel),
        state=startSG.get_volume
    ),
    Window(
        Const('Укажите дату начала'),
        Calendar(id='get_date', on_click=getters.get_date), # возможно надо будет добавить кнопку сегодняшней даты
        SwitchTo(Const('🔙Назад'), id='back_get_volume', state=startSG.get_volume),
        state=startSG.get_date
    ),
    Window(
        Const('Выберите время начала'),
        Row(
            Button(Const('10:00'), id='morning_time_choose', on_click=getters.time_choose),
            Button(Const('18:00'), id='evening_time_choose', on_click=getters.time_choose),
        ),
        SwitchTo(Const('🔙Назад'), id='back_get_date', state=startSG.get_date),
        state=startSG.get_time
    ),
    Window(
        Const('Выберите услугу'),
        Column(
            Button(Const('Подписчики (500₽)'), id='397_service_choose', on_click=getters.service_choose),
            Button(Const('Подписчики (160₽)'), id='297_service_choose', on_click=getters.service_choose),
        ),
        SwitchTo(Const('🔙Назад'), id='back_get_time', state=startSG.get_time),
        state=startSG.choose_service
    ),
    Window(
        Format('На канал с ссылкой <u>{channel}</u> <u>{date}</u> в <u>{time}</u> начнется накрутка '
               'аудитории по услуге <u> подписчики {service}</u> в кол-ве <u>{volume}</u> человек, верно?'),
        Row(
            Button(Const('Да'), id='add_task', on_click=getters.add_task),
            SwitchTo(Const('Изменить'), id='input_again_switcher', state=startSG.get_channel),
        ),
        SwitchTo(Const('🔙Назад'), id='back_choose_service', state=startSG.choose_service),
        getter=getters.confirm_task_getter,
        state=startSG.confirm_task
    ),
)