from datetime import date, datetime, time

from sqlalchemy import ColumnElement, and_, func, or_, select
from sqlalchemy.orm import Session

from app.database.models.order import Order


def purchase_period_filter(start_date: date, end_date: date) -> ColumnElement[bool]:
    return and_(
        Order.order_purchase_timestamp >= datetime.combine(start_date, time.min),
        Order.order_purchase_timestamp <= datetime.combine(end_date, time.max),
    )


class OrderRepository:
    def __init__(self, session: Session):
        self.session = session

    def count_by_purchase_period(self, start_date: date, end_date: date) -> int:
        statement = select(func.count()).select_from(Order).where(
            purchase_period_filter(start_date, end_date)
        )
        return self.session.execute(statement).scalar_one()

    def count_by_status(self, start_date: date, end_date: date) -> list[tuple[str | None, int]]:
        count = func.count()
        statement = (
            select(Order.order_status, count)
            .where(purchase_period_filter(start_date, end_date))
            .group_by(Order.order_status)
            .order_by(count.desc(), Order.order_status.asc().nulls_last())
        )
        return [(status, total) for status, total in self.session.execute(statement)]

    def count_by_purchase_periods(
        self, first_period: tuple[date, date], second_period: tuple[date, date]
    ) -> tuple[int, int]:
        first = purchase_period_filter(*first_period)
        second = purchase_period_filter(*second_period)
        statement = (
            select(func.count().filter(first), func.count().filter(second))
            .select_from(Order)
            .where(or_(first, second))
        )
        first_count, second_count = self.session.execute(statement).one()
        return first_count, second_count
