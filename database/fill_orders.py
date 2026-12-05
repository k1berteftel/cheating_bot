from time import time

from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert

from database.model import FillOrderTable as Order, FillSlotTable as Slot
from utils.data_funcs import MIN_FILL_VOLUME


active_slots = (
    select(Slot.order_id)
    .where(Slot.order_id == Order.id, Slot.status.in_(('pending', 'sending')))
    .correlate(Order)
    .exists()
)


class FillOrders:
    def __init__(self, sessions):
        self.sessions = sessions

    async def create(self, order_id, owner, channel, service, requested, start, quantities):
        if len(quantities) != MIN_FILL_VOLUME or any(quantity < 1 for quantity in quantities):
            raise ValueError('Заказ должен содержать 24 заявки минимум по одному подписчику')
        async with self.sessions.begin() as db:
            created = await db.scalar(
                insert(Order)
                .values(id=order_id, owner=owner, channel=channel, service=service, requested=requested)
                .on_conflict_do_nothing(index_elements=[Order.id])
                .returning(Order.id)
            )
            if created:
                start_at = start.timestamp()
                db.add_all([
                    Slot(order_id=order_id, hour=hour, quantity=quantity,
                         scheduled_at=start_at + hour * 3600, next_attempt=start_at + hour * 3600)
                    for hour, quantity in enumerate(quantities)
                ])
                await db.flush()
            count = await db.scalar(
                select(func.count()).select_from(Slot).join(Order)
                .where(Slot.order_id == order_id, Order.owner == owner)
            )
            if count != MIN_FILL_VOLUME:
                raise ValueError('Не удалось сохранить все 24 заявки')
        return count

    async def list_orders(self, owner):
        async with self.sessions() as db:
            starts = func.min(Slot.scheduled_at).label('starts')
            return (await db.execute(
                select(Order.id, Order.channel, starts, func.max(Slot.scheduled_at).label('ends'))
                .join(Slot).where(Order.owner == owner, Order.cancelled.is_(False), active_slots)
                .group_by(Order.id, Order.channel).order_by(starts.desc(), Order.id)
            )).mappings().all()

    async def detail(self, owner, order_id):
        async with self.sessions() as db:
            return (await db.execute(
                select(Order.channel, Order.service, Order.requested, *Slot.__table__.c)
                .join_from(Order, Slot)
                .where(Order.owner == owner, Order.id == order_id, Order.cancelled.is_(False), active_slots)
                .order_by(Slot.hour)
            )).mappings().all()

    async def cancel(self, owner, order_id):
        async with self.sessions.begin() as db:
            order = await db.scalar(
                select(Order).where(Order.id == order_id, Order.owner == owner).with_for_update()
            )
            if order is None:
                return 0
            order.cancelled = True
            result = await db.execute(
                update(Slot).where(Slot.order_id == order_id, Slot.status == 'pending')
                .values(status='cancelled')
            )
            return result.rowcount

    async def purge_finished(self):
        # Уведомления используют данные слота вплоть до окончания доставки.
        unfinished = (
            select(Slot.order_id)
            .where(
                Slot.order_id == Order.id,
                or_(Slot.status.in_(('pending', 'sending')), Slot.notice_at.is_not(None)),
            )
            .correlate(Order)
            .exists()
        )
        async with self.sessions.begin() as db:
            order_ids = (await db.scalars(
                select(Order.id).where(~unfinished).order_by(Order.id)
                .limit(100).with_for_update(of=Order, skip_locked=True)
            )).all()
            if order_ids:
                await db.execute(delete(Slot).where(Slot.order_id.in_(order_ids)))
                await db.execute(delete(Order).where(Order.id.in_(order_ids)))

    async def claim(self):
        now = time()
        async with self.sessions.begin() as db:
            await db.execute(
                update(Slot).where(Slot.status == 'sending', Slot.claimed_at < now - 120)
                .values(status='uncertain', error='Прервана отправка', notice_at=now)
            )
            row = (await db.execute(
                select(Slot, Order.channel, Order.service).join(Order)
                .where(Slot.status == 'pending', Slot.next_attempt <= now)
                .order_by(Slot.next_attempt, Slot.scheduled_at, Slot.order_id, Slot.hour)
                .limit(1).with_for_update(of=Slot, skip_locked=True)
            )).first()
            if row is None:
                return None
            slot, channel, service = row
            slot.status = 'sending'
            slot.claimed_at = now
            slot.attempts += 1
            return dict(order_id=slot.order_id, hour=slot.hour, attempts=slot.attempts,
                        channel=channel, service=service, quantity=slot.quantity)

    async def complete(self, slot, status, *, remote_id=None, error=None, delay=0):
        now = time()
        async with self.sessions.begin() as db:
            order = await db.scalar(
                select(Order).where(Order.id == slot['order_id']).with_for_update()
            )
            if status == 'pending' and order.cancelled:
                status = 'cancelled'
            await db.execute(
                update(Slot).where(Slot.order_id == slot['order_id'], Slot.hour == slot['hour'],
                                   Slot.status == 'sending', Slot.attempts == slot['attempts'])
                .values(status=status, remote_id=remote_id, error=error, next_attempt=now + delay,
                        notice_at=now if status in ('failed', 'uncertain') else None)
            )

    async def claim_notice(self):
        now = time()
        async with self.sessions.begin() as db:
            row = (await db.execute(
                select(Slot, Order.owner, Order.channel).join(Order)
                .where(Slot.notice_at <= now).order_by(Slot.notice_at, Slot.order_id, Slot.hour)
                .limit(1).with_for_update(of=Slot, skip_locked=True)
            )).first()
            if row is None:
                return None
            slot, owner, channel = row
            slot.notice_at = now + 120
            return dict(order_id=slot.order_id, hour=slot.hour, lease=slot.notice_at,
                        owner=owner, channel=channel, scheduled_at=slot.scheduled_at,
                        quantity=slot.quantity, status=slot.status, error=slot.error)

    async def complete_notice(self, notice, retry_after=None):
        async with self.sessions.begin() as db:
            await db.execute(
                update(Slot).where(Slot.order_id == notice['order_id'], Slot.hour == notice['hour'],
                                   Slot.notice_at == notice['lease'])
                .values(notice_at=None if retry_after is None else time() + retry_after)
            )
