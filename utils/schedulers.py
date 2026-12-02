import argparse
import logging
import sys
from datetime import datetime, time, timedelta

from apscheduler.schedulers.asyncio import AsyncIOScheduler

from utils.data_funcs import MIN_FILL_VOLUME, get_sub_groups
from utils.request_funcs import create_task


logger = logging.getLogger(__name__)


def start_fill_process(
    scheduler: AsyncIOScheduler,
    channel: str,
    volume: int,
    date: datetime,
) -> int:
    if date.tzinfo is None:
        date = date.replace(tzinfo=scheduler.timezone)
    if date <= datetime.now(scheduler.timezone):
        raise ValueError('Выберите дату и время в будущем')

    morning = date.hour == 10
    group = get_sub_groups(volume, 'morning' if morning else 'evening')
    job_ids = []
    try:
        for hour, quantity in enumerate(group):
            job = scheduler.add_job(
                create_task,
                trigger='date',
                run_date=date + timedelta(hours=hour),
                args=[channel, quantity],
            )
            job_ids.append(job.id)
    except Exception:
        for job_id in job_ids:
            scheduler.remove_job(job_id)
        raise
    return len(job_ids)


def fill_schedule(
    volumes: tuple[int, ...] = (24, 100, 500, 1000, 2000),
    start_times: tuple[time, ...] = (time(10), time(18)),
) -> None:
    """Печатает отчёт по тестовым сценариям для передачи заказчику."""
    tomorrow = datetime.now(AsyncIOScheduler().timezone).date() + timedelta(days=1)
    logger.info(
        "Проверка расписания добавления подписчиков\n"
        "В отчёте приведены результаты расчёта. Заявки в сервис не отправлялись."
    )
    for volume in volumes:
        for start_time in start_times:
            # Планировщик остаётся выключенным. Заявки доступны для чтения.
            scheduler = AsyncIOScheduler()
            start = datetime.combine(tomorrow, start_time, tzinfo=scheduler.timezone)
            count = start_fill_process(scheduler, "https://t.me/example", volume, start)
            jobs = sorted(scheduler.get_jobs(), key=lambda job: job.trigger.run_date)
            quantities = [job.args[1] for job in jobs]
            if (
                count != MIN_FILL_VOLUME
                or len(jobs) != count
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
            for job, quantity in zip(jobs, quantities):
                run_at = job.trigger.run_date
                day = "День старта" if run_at.date() == start.date() else "Следующий день"
                logger.info("  %s, %s — %d (%d процента)", day, run_at.strftime("%H:%M"), quantity, round(quantity/volume*100, 2))


# if __name__ == "__main__":
#     logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stdout)
#     logging.getLogger("apscheduler.scheduler").setLevel(logging.WARNING)
#     parser = argparse.ArgumentParser(description="Отчёт по тестовым расчётам расписания")
#     parser.add_argument("--volumes", nargs="+", type=int, help="Объёмы заказов через пробел")
#     args = parser.parse_args()
#     if args.volumes is None:
#         fill_schedule()
#     else:
#         if any(volume < MIN_FILL_VOLUME for volume in args.volumes):
#             parser.error(f"Минимальный объём заказа — {MIN_FILL_VOLUME} подписчика")
#         fill_schedule(volumes=tuple(args.volumes))
