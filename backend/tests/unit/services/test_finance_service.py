from datetime import date
from decimal import Decimal
from unittest.mock import Mock

import pytest

from app.repositories.payment_repository import PaymentAggregate, PaymentPeriodAmount, PaymentRepository
from app.services.finance_service import FinanceService


def test_payment_summary_keeps_decimal_precision_and_uses_distinct_order_denominator():
    repository = Mock(spec=PaymentRepository)
    repository.summarize_by_purchase_period.return_value = [
        PaymentAggregate(None, Decimal("3.21"), 4, 1, 2),
        PaymentAggregate("credit_card", Decimal("3.10"), 2, 0, 2),
        PaymentAggregate(None, Decimal("0.11"), 2, 1, 1),
    ]

    result = FinanceService(repository).summarize_payments("2018-03-01", "2018-03-31")

    repository.summarize_by_purchase_period.assert_called_once_with(date(2018, 3, 1), date(2018, 3, 31))
    assert result == {
        "start_date": "2018-03-01",
        "end_date": "2018-03-31",
        "total_amount": "3.21",
        "payment_count": 4,
        "orders_with_amount": 2,
        "missing_amount_count": 1,
        "average_amount_per_order": "1.61",
        "by_method": [
            {"payment_type": "credit_card", "total_amount": "3.10", "payment_count": 2},
            {"payment_type": None, "total_amount": "0.11", "payment_count": 2},
        ],
    }


@pytest.mark.parametrize(
    ("first", "second", "difference", "change"),
    [
        (Decimal("3.00"), Decimal("2.00"), "-1.00", "-33.33"),
        (Decimal("0.00"), Decimal("3.00"), "3.00", None),
        (None, None, "0.00", None),
    ],
)
def test_payment_comparison_preserves_reference_and_handles_zero(first, second, difference, change):
    repository = Mock(spec=PaymentRepository)
    repository.compare_by_purchase_periods.return_value = (
        PaymentPeriodAmount(first, 2), PaymentPeriodAmount(second, 0)
    )

    result = FinanceService(repository).compare_payments(
        "2018-04-01", "2018-04-30", "2018-03-01", "2018-03-31"
    )

    repository.compare_by_purchase_periods.assert_called_once_with(
        (date(2018, 4, 1), date(2018, 4, 30)), (date(2018, 3, 1), date(2018, 3, 31))
    )
    assert result == {
        "first_period": {
            "start_date": "2018-04-01", "end_date": "2018-04-30",
            "total_amount": str(first) if first is not None else "0.00", "missing_amount_count": 2,
        },
        "second_period": {
            "start_date": "2018-03-01", "end_date": "2018-03-31",
            "total_amount": str(second) if second is not None else "0.00", "missing_amount_count": 0,
        },
        "difference": difference,
        "change_percent": change,
    }


def test_finance_service_validates_dates_before_querying_payments():
    repository = Mock(spec=PaymentRepository)
    service = FinanceService(repository)

    with pytest.raises(ValueError):
        service.summarize_payments("2018-02-29", "2018-03-01")
    with pytest.raises(ValueError):
        service.compare_payments("2018-03-01", "2018-03-31", "2018-04-30", "2018-04-01")

    repository.summarize_by_purchase_period.assert_not_called()
    repository.compare_by_purchase_periods.assert_not_called()
