import argparse
import asyncio
import logging
import sys
from datetime import date, datetime, time, timedelta
from typing import TYPE_CHECKING
from zoneinfo import ZoneInfo

from sqlalchemy.exc import OperationalError

from utils.data_funcs import MIN_FILL_VOLUME, get_sub_groups

if TYPE_CHECKING:
    from database.fill_orders import FillOrders


logger = logging.getLogger(__name__)
FILL_TIMEZONE = ZoneInfo("Europe/Moscow")


def calculate_fill_schedule(volume: int, date: datetime) -> list[tuple[datetime, int]]:
    if date.tzinfo is None:
        date = date.replace(tzinfo=FILL_TIMEZONE)
    mode = 'morning' if date.hour == 10 else 'evening'
    return [
        (date + timedelta(hours=hour), quantity)
        for hour, quantity in enumerate(get_sub_groups(volume, mode))
    ]


class PastStartError(ValueError):
    pass


async def schedule_fill_order(
    store: "FillOrders",
    *,
    order_id: str,
    owner: int,
    channel: str,
    service: int,
    volume: int,
    start_date: str,
    start_time: str,
) -> int:
    start = datetime.combine(
        date.fromisoformat(start_date),
        time.fromisoformat(start_time),
        tzinfo=FILL_TIMEZONE,
    )
    if start <= datetime.now(FILL_TIMEZONE):
        raise PastStartError("Выберите дату и время в будущем")

    quantities = [quantity for _, quantity in calculate_fill_schedule(volume, start)]
    for delay in (1, 2):
        try:
            return await store.create(order_id, owner, channel, service, volume, start, quantities)
        except OperationalError:
            await asyncio.sleep(delay)
    return await store.create(order_id, owner, channel, service, volume, start, quantities)


def fill_schedule(
    volumes: tuple[int, ...] = (24, 100, 500, 1000, 2000),
    start_times: tuple[time, ...] = (time(10), time(18)),
) -> None:
    """Печатает отчёт по тестовым сценариям для передачи заказчику."""
    tomorrow = datetime.now(FILL_TIMEZONE).date() + timedelta(days=1)
    logger.info(
        "Проверка расписания добавления подписчиков\n"
        "В отчёте приведены результаты расчёта. Заявки в сервис не отправлялись."
    )
    for volume in volumes:
        for start_time in start_times:
            start = datetime.combine(tomorrow, start_time, tzinfo=FILL_TIMEZONE)
            slots = calculate_fill_schedule(volume, start)
            quantities = [quantity for _, quantity in slots]
            count = len(slots)
            if (
                count != MIN_FILL_VOLUME
                or any(quantity < 1 for quantity in quantities)
                or abs(sum(quantities) - volume) > volume // 20
            ):
                raise AssertionError(f"Некорректные заявки для объёма {volume} на {start:%H:%M}")

            total = sum(quantities)
            difference = total - volume
            logger.info("\nЗаказ на %d подписчиков, старт в %s", volume, start.strftime("%H:%M"))
            logger.info("Подписчиков по расписанию — %d", total)
            logger.info("Количество почасовых заявок — %d", count)
            logger.info("Отклонение от заказа — %+.2f%%", difference * 100 / volume)
            if difference == 0:
                logger.info("Запланированный объём совпадает с заказом.")
            elif difference < 0:
                logger.info("Запланировано на %d меньше, чем запрошено.", -difference)
            else:
                logger.info("Запланировано на %d больше, чем запрошено.", difference)

            logger.info("Расписание по времени")
            for run_at, quantity in slots:
                day = "День старта" if run_at.date() == start.date() else "Следующий день"
                logger.info("  %s, %s — %d (%d процента)", day, run_at.strftime("%H:%M"), quantity, round(quantity/volume*100, 2))


# if __name__ == "__main__":
#     logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stdout)
#     parser = argparse.ArgumentParser(description="Отчёт по тестовым расчётам расписания")
#     parser.add_argument("--volumes", nargs="+", type=int)
#     args = parser.parse_args()
#     if args.volumes:
#         if any(volume < MIN_FILL_VOLUME for volume in args.volumes):
#             parser.error(f"Минимальный объём заказа — {MIN_FILL_VOLUME} подписчика")
#         fill_schedule(volumes=tuple(args.volumes))
#     else:
#         fill_schedule()
