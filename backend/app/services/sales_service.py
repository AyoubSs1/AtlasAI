from typing import TypedDict

from app.periods import parse_period
from app.repositories.order_repository import OrderRepository


class OrderCount(TypedDict):
    start_date: str
    end_date: str
    order_count: int


class StatusCount(TypedDict):
    status: str | None
    order_count: int


class OrderCountByStatus(OrderCount):
    by_status: list[StatusCount]


class OrderCountComparison(TypedDict):
    first_period: OrderCount
    second_period: OrderCount
    difference: int
    change_percent: float | None


class SalesService:
    def __init__(self, repository: OrderRepository):
        self.repository = repository

    def count_orders(self, start_date: str, end_date: str) -> OrderCount:
        start, end = parse_period(start_date, end_date)
        return {
            "start_date": start_date,
            "end_date": end_date,
            "order_count": self.repository.count_by_purchase_period(start, end),
        }

    def count_orders_by_status(self, start_date: str, end_date: str) -> OrderCountByStatus:
        start, end = parse_period(start_date, end_date)
        rows = self.repository.count_by_status(start, end)
        return {
            "start_date": start_date,
            "end_date": end_date,
            "order_count": sum(total for _, total in rows),
            "by_status": [{"status": status, "order_count": total} for status, total in rows],
        }

    def compare_order_counts(
        self,
        first_start_date: str,
        first_end_date: str,
        second_start_date: str,
        second_end_date: str,
    ) -> OrderCountComparison:
        first = parse_period(first_start_date, first_end_date)
        second = parse_period(second_start_date, second_end_date)
        first_count, second_count = self.repository.count_by_purchase_periods(first, second)
        difference = second_count - first_count
        return {
            "first_period": {
                "start_date": first_start_date,
                "end_date": first_end_date,
                "order_count": first_count,
            },
            "second_period": {
                "start_date": second_start_date,
                "end_date": second_end_date,
                "order_count": second_count,
            },
            "difference": difference,
            "change_percent": round(100 * difference / first_count, 2) if first_count else None,
        }
