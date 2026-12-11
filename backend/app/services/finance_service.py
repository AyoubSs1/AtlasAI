from decimal import Decimal, ROUND_HALF_UP
from typing import TypedDict

from app.periods import parse_period
from app.repositories.payment_repository import PaymentRepository

ZERO = Decimal("0.00")
CENT = Decimal("0.01")


class PaymentMethodSummary(TypedDict):
    payment_type: str | None
    total_amount: str
    payment_count: int


class PaymentPeriodTotal(TypedDict):
    start_date: str
    end_date: str
    total_amount: str
    missing_amount_count: int


class PaymentSummary(PaymentPeriodTotal):
    payment_count: int
    orders_with_amount: int
    average_amount_per_order: str | None
    by_method: list[PaymentMethodSummary]


class PaymentComparison(TypedDict):
    first_period: PaymentPeriodTotal
    second_period: PaymentPeriodTotal
    difference: str
    change_percent: str | None


def _decimal_text(value: Decimal) -> str:
    return format(value.quantize(CENT, rounding=ROUND_HALF_UP), "f")


class FinanceService:
    def __init__(self, repository: PaymentRepository):
        self.repository = repository

    def summarize_payments(self, start_date: str, end_date: str) -> PaymentSummary:
        start, end = parse_period(start_date, end_date)
        total, *methods = self.repository.summarize_by_purchase_period(start, end)
        amount = total.amount or ZERO
        average = (
            _decimal_text(amount / total.orders_with_amount) if total.orders_with_amount else None
        )

        return {
            "start_date": start_date,
            "end_date": end_date,
            "total_amount": _decimal_text(amount),
            "payment_count": total.payment_count,
            "missing_amount_count": total.missing_amount_count,
            "orders_with_amount": total.orders_with_amount,
            "average_amount_per_order": average,
            "by_method": [
                {
                    "payment_type": row.payment_type,
                    "total_amount": _decimal_text(row.amount or ZERO),
                    "payment_count": row.payment_count,
                }
                for row in methods
            ],
        }

    def compare_payments(
        self,
        first_start_date: str,
        first_end_date: str,
        second_start_date: str,
        second_end_date: str,
    ) -> PaymentComparison:
        first = parse_period(first_start_date, first_end_date)
        second = parse_period(second_start_date, second_end_date)
        first_result, second_result = self.repository.compare_by_purchase_periods(first, second)
        first_amount, second_amount = first_result.amount or ZERO, second_result.amount or ZERO
        difference = second_amount - first_amount

        return {
            "first_period": {
                "start_date": first_start_date,
                "end_date": first_end_date,
                "total_amount": _decimal_text(first_amount),
                "missing_amount_count": first_result.missing_amount_count,
            },
            "second_period": {
                "start_date": second_start_date,
                "end_date": second_end_date,
                "total_amount": _decimal_text(second_amount),
                "missing_amount_count": second_result.missing_amount_count,
            },
            "difference": _decimal_text(difference),
            "change_percent": _decimal_text(difference / first_amount * 100) if first_amount else None,
        }
