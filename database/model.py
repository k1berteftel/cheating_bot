from typing import List
import datetime

from sqlalchemy import BigInteger, VARCHAR, ForeignKey, Boolean, Integer, String, Float, CheckConstraint, Index
from sqlalchemy.orm import Mapped, mapped_column, relationship, DeclarativeBase
from sqlalchemy.ext.asyncio import AsyncAttrs


class Base(AsyncAttrs, DeclarativeBase):
    pass


class UsersTable(Base):
    __tablename__ = 'users'

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)

    user_id: Mapped[int] = mapped_column(BigInteger, unique=True)
    accounts: Mapped[List['AccountsTable']] = relationship('AccountsTable', lazy="selectin", cascade='delete', uselist=True)


class AccountsTable(Base):
    __tablename__ = 'accounts'

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)

    user_id: Mapped[int] = mapped_column(ForeignKey('users.user_id', ondelete='CASCADE'))
    name: Mapped[str] = mapped_column(VARCHAR)
    login: Mapped[str] = mapped_column(VARCHAR)
    password: Mapped[str] = mapped_column(VARCHAR)
    cookies: Mapped[str] = mapped_column(VARCHAR, default=None, nullable=True)


class FillOrderTable(Base):
    __tablename__ = 'fill_orders'

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    owner: Mapped[int] = mapped_column(BigInteger, index=True)
    channel: Mapped[str] = mapped_column(String)
    service: Mapped[int] = mapped_column(Integer)
    requested: Mapped[int] = mapped_column(Integer)
    cancelled: Mapped[bool] = mapped_column(Boolean, default=False)


class FillSlotTable(Base):
    __tablename__ = 'fill_slots'
    __table_args__ = (
        CheckConstraint('hour BETWEEN 0 AND 23'),
        CheckConstraint('quantity >= 1'),
        Index('ix_fill_slots_due', 'status', 'next_attempt'),
        Index('ix_fill_slots_notice', 'notice_at'),
    )

    order_id: Mapped[str] = mapped_column(ForeignKey('fill_orders.id'), primary_key=True)
    hour: Mapped[int] = mapped_column(Integer, primary_key=True)
    quantity: Mapped[int] = mapped_column(Integer)
    scheduled_at: Mapped[float] = mapped_column(Float)
    next_attempt: Mapped[float] = mapped_column(Float)
    status: Mapped[str] = mapped_column(String, default='pending')
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    claimed_at: Mapped[float | None] = mapped_column(Float)
    remote_id: Mapped[int | None] = mapped_column(BigInteger)
    error: Mapped[str | None] = mapped_column(String)
    notice_at: Mapped[float | None] = mapped_column(Float)
