from datetime import date
from unittest.mock import Mock

import pytest

from app.repositories.order_repository import OrderRepository
from app.services.sales_service import SalesService


def test_sales_service_passes_dates_to_repository():
    repository = Mock(spec=OrderRepository)
    repository.count_by_purchase_period.return_value = 15

    result = SalesService(repository).count_orders("2018-03-01", "2018-03-31")

    repository.count_by_purchase_period.assert_called_once_with(date(2018, 3, 1), date(2018, 3, 31))
    assert result == {"start_date": "2018-03-01", "end_date": "2018-03-31", "order_count": 15}


def test_sales_service_derives_total_from_all_status_buckets():
    repository = Mock(spec=OrderRepository)
    repository.count_by_status.return_value = [("delivered", 5), ("canceled", 2), (None, 1)]

    result = SalesService(repository).count_orders_by_status("2018-03-01", "2018-03-31")

    repository.count_by_status.assert_called_once_with(date(2018, 3, 1), date(2018, 3, 31))
    repository.count_by_purchase_period.assert_not_called()
    assert result == {
        "start_date": "2018-03-01",
        "end_date": "2018-03-31",
        "order_count": 8,
        "by_status": [
            {"status": "delivered", "order_count": 5},
            {"status": "canceled", "order_count": 2},
            {"status": None, "order_count": 1},
        ],
    }


@pytest.mark.parametrize(
    ("counts", "difference", "change_percent"),
    [((10, 15), 5, 50.0), ((3, 1), -2, -66.67), ((5, 5), 0, 0.0), ((0, 5), 5, None)],
)
def test_sales_service_compares_second_period_to_first(counts, difference, change_percent):
    repository = Mock(spec=OrderRepository)
    repository.count_by_purchase_periods.return_value = counts

    result = SalesService(repository).compare_order_counts(
        "2018-04-01", "2018-04-30", "2018-03-01", "2018-03-31"
    )

    repository.count_by_purchase_periods.assert_called_once_with(
        (date(2018, 4, 1), date(2018, 4, 30)), (date(2018, 3, 1), date(2018, 3, 31))
    )
    assert result == {
        "first_period": {"start_date": "2018-04-01", "end_date": "2018-04-30", "order_count": counts[0]},
        "second_period": {"start_date": "2018-03-01", "end_date": "2018-03-31", "order_count": counts[1]},
        "difference": difference,
        "change_percent": change_percent,
    }


def test_sales_service_validates_both_periods_before_comparing():
    repository = Mock(spec=OrderRepository)

    with pytest.raises(ValueError):
        SalesService(repository).compare_order_counts(
            "2018-03-01", "2018-03-31", "2018-04-30", "2018-04-01"
        )

    repository.count_by_purchase_periods.assert_not_called()


@pytest.mark.parametrize("method", ["count_orders", "count_orders_by_status"])
@pytest.mark.parametrize(
    ("start_date", "end_date"),
    [("2018-02-30", "2018-03-31"), ("20180301", "2018-03-31"), ("2018-03-31", "2018-03-01")],
)
def test_sales_service_rejects_invalid_period_before_query(method, start_date, end_date):
    repository = Mock(spec=OrderRepository)

    with pytest.raises(ValueError):
        getattr(SalesService(repository), method)(start_date, end_date)

    repository.count_by_purchase_period.assert_not_called()
    repository.count_by_status.assert_not_called()
