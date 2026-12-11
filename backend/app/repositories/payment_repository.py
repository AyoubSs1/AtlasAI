from datetime import date
from decimal import Decimal
from typing import NamedTuple

from sqlalchemy import distinct, func, or_, select, tuple_
from sqlalchemy.orm import Session

from app.database.models.order import Order
from app.database.models.order_payment import OrderPayment
from app.repositories.order_repository import purchase_period_filter


class PaymentAggregate(NamedTuple):
    payment_type: str | None
    amount: Decimal | None
    payment_count: int
    missing_amount_count: int
    orders_with_amount: int


class PaymentPeriodAmount(NamedTuple):
    amount: Decimal | None
    missing_amount_count: int


class PaymentRepository:
    def __init__(self, session: Session):
        self.session = session

    def summarize_by_purchase_period(
        self, start_date: date, end_date: date
    ) -> list[PaymentAggregate]:
        payment_type = OrderPayment.payment_type
        value = OrderPayment.payment_value
        amount = func.sum(value)
        statement = (
            select(
                payment_type,
                amount,
                func.count(),
                func.count().filter(value.is_(None)),
                func.count(distinct(OrderPayment.order_id)).filter(value.is_not(None)),
            )
            .select_from(OrderPayment)
            .join(Order, OrderPayment.order_id == Order.order_id)
            .where(purchase_period_filter(start_date, end_date))
            .group_by(func.grouping_sets(tuple_(payment_type), tuple_()))
            .order_by(
                func.grouping(payment_type).desc(),
                amount.desc().nulls_last(),
                payment_type.asc().nulls_last(),
            )
        )
        # GROUPING puts the grand total first, even when a separate NULL method exists.
        return [PaymentAggregate(*row) for row in self.session.execute(statement)]

    def compare_by_purchase_periods(
        self, first_period: tuple[date, date], second_period: tuple[date, date]
    ) -> tuple[PaymentPeriodAmount, PaymentPeriodAmount]:
        first = purchase_period_filter(*first_period)
        second = purchase_period_filter(*second_period)
        value = OrderPayment.payment_value
        statement = (
            select(
                func.sum(value).filter(first),
                func.count().filter(first, value.is_(None)),
                func.sum(value).filter(second),
                func.count().filter(second, value.is_(None)),
            )
            .select_from(OrderPayment)
            .join(Order, OrderPayment.order_id == Order.order_id)
            .where(or_(first, second))
        )
        first_value, first_missing, second_value, second_missing = (
            self.session.execute(statement).one()
        )
        return (
            PaymentPeriodAmount(first_value, first_missing),
            PaymentPeriodAmount(second_value, second_missing),
        )
