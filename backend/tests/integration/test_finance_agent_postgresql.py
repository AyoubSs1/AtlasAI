import json
from datetime import datetime
from decimal import Decimal
from unittest.mock import Mock, patch

import pytest
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage
from sqlalchemy import insert, text
from sqlalchemy.orm import Session

from app.agents.finance_agent import build_finance_agent
from app.database.connection import engine
from app.database.models.order import Order
from app.database.models.order_payment import OrderPayment


@pytest.fixture
def temporary_payments():
    orders = [
        ("before", datetime(2018, 2, 28, 23, 59, 59, 999999), "delivered"),
        ("first", datetime(2018, 3, 1), "delivered"),
        ("last", datetime(2018, 3, 31, 23, 59, 59, 999999), "canceled"),
        ("after", datetime(2018, 4, 1), "approved"),
        ("undated", None, "created"),
        ("unknown-amount", datetime(2018, 3, 5), "delivered"),
        ("unpaid", datetime(2018, 3, 8), "created"),
    ]
    payments = [
        ("before", 1, "credit_card", Decimal("999.00"), 1),
        ("first", 1, "credit_card", Decimal("0.10"), 3),
        ("first", 2, "voucher", Decimal("0.20"), 1),
        ("first", 3, None, None, 1),
        ("last", 1, "credit_card", Decimal("5.00"), 1),
        ("last", 2, None, Decimal("0.00"), 1),
        ("after", 1, "debit_card", Decimal("9.00"), 1),
        ("undated", 1, "credit_card", Decimal("77.00"), 1),
        ("unknown-amount", 1, "credit_card", None, 1),
    ]
    with engine.begin() as connection:
        connection.execute(text("CREATE TEMP TABLE orders (LIKE orders) ON COMMIT DROP"))
        connection.execute(text("CREATE TEMP TABLE order_payments (LIKE order_payments) ON COMMIT DROP"))
        connection.execute(insert(Order), [
            {
                "order_id": order_id, "customer_id": "test-customer",
                "order_purchase_timestamp": timestamp, "order_status": status,
            }
            for order_id, timestamp, status in orders
        ])
        connection.execute(insert(OrderPayment), [
            {
                "order_id": order_id, "payment_sequential": sequence, "payment_type": method,
                "payment_value": amount, "payment_installments": installments,
            }
            for order_id, sequence, method, amount, installments in payments
        ])
        with patch("app.tools.finance_tools.SessionLocal", side_effect=lambda: Session(bind=connection)):
            yield


def invoke_finance(request, tool_name, **args):
    model = Mock(spec=BaseChatModel)
    model.bind_tools.return_value.invoke.return_value = AIMessage(
        content="",
        tool_calls=[{"name": tool_name, "args": args, "id": "payment-lookup"}],
    )
    messages = build_finance_agent(model).invoke(
        {"messages": [HumanMessage(content=request)]}
    )["messages"]
    return json.loads(messages[-2].text), messages[-1].content


def test_finance_summary_joins_orders_and_aggregates_known_amounts(temporary_payments):
    result, answer = invoke_finance(
        "Donne-moi le total des paiements et leur répartition par mode en mars 2018.",
        "get_payment_summary", start_date="2018-03-01", end_date="2018-03-31",
    )

    assert result == {
        "start_date": "2018-03-01", "end_date": "2018-03-31",
        "total_amount": "5.30", "payment_count": 6, "orders_with_amount": 2,
        "missing_amount_count": 2, "average_amount_per_order": "2.65",
        "by_method": [
            {"payment_type": "credit_card", "total_amount": "5.10", "payment_count": 3},
            {"payment_type": "voucher", "total_amount": "0.20", "payment_count": 1},
            {"payment_type": None, "total_amount": "0.00", "payment_count": 2},
        ],
    }
    assert "Montant total renseigné — 5,30" in answer


def test_finance_summary_returns_zero_for_empty_period(temporary_payments):
    result, answer = invoke_finance(
        "Montant total des paiements en mars 2020 ?", "get_payment_summary",
        start_date="2020-03-01", end_date="2020-03-31",
    )

    assert result["total_amount"] == "0.00"
    assert result["payment_count"] == result["missing_amount_count"] == 0
    assert result["average_amount_per_order"] is None
    assert result["by_method"] == []
    assert "indisponible" in answer


def test_finance_comparison_counts_shared_dates_in_both_periods(temporary_payments):
    result, answer = invoke_finance(
        "Compare les paiements de mars 2018 à ceux du 2018-03-31 au 2018-04-01.",
        "compare_payment_totals",
        first_start_date="2018-03-01", first_end_date="2018-03-31",
        second_start_date="2018-03-31", second_end_date="2018-04-01",
    )

    assert result["first_period"]["total_amount"] == "5.30"
    assert result["first_period"]["missing_amount_count"] == 2
    assert result["second_period"]["total_amount"] == "14.00"
    assert result["second_period"]["missing_amount_count"] == 0
    assert result["difference"] == "8.70"
    assert result["change_percent"] == "164.15"
    assert "seconde période moins première) — +8,70" in answer
