from aiogram.fsm.state import State, StatesGroup

# Обычная группа состояний


class startSG(StatesGroup):
    start = State()

    account_choose = State()
    del_account = State()

    get_channel = State()
    get_volume = State()
    get_date = State()
    get_time = State()
    choose_service = State()
    confirm_task = State()

    tasks_menu = State()
    disable_task = State()
    job_menu = State()
