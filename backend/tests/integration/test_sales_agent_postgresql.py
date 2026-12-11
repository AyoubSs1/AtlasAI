from datetime import datetime
from unittest.mock import Mock, patch

import pytest
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage
from sqlalchemy import insert, text
from sqlalchemy.orm import Session

from app.agents.sales_agent import build_sales_agent
from app.database.connection import engine
from app.database.models.order import Order


@pytest.fixture
def temporary_orders():
    timestamps = [
        (datetime(2018, 2, 28, 23, 59, 59, 999999), "delivered"),
        (datetime(2018, 3, 1), "delivered"),
        (datetime(2018, 3, 1, 10), "delivered"),
        (datetime(2018, 3, 31, 23, 59, 59, 999999), "canceled"),
        (datetime(2018, 3, 31, 23, 59, 59, 999999), None),
        (datetime(2018, 4, 1), "delivered"),
        (None, "created"),
    ]
    rows = [
        {
            "order_id": str(index),
            "customer_id": "test-customer",
            "order_status": status,
            "order_purchase_timestamp": stamp,
        }
        for index, (stamp, status) in enumerate(timestamps)
    ]
    with engine.begin() as connection:
        connection.execute(text("CREATE TEMP TABLE orders (LIKE orders) ON COMMIT DROP"))
        connection.execute(insert(Order), rows)
        with patch("app.tools.sales_tools.SessionLocal", return_value=Session(bind=connection)):
            yield


@pytest.mark.parametrize(
    ("tool_name", "request_text", "expected_breakdown"),
    [
        ("count_orders", "Combien de commandes en mars 2018 ?", []),
        (
            "count_orders_by_status",
            "Quelle est la répartition des commandes par statut en mars 2018 ?",
            ["- delivered — 2", "- canceled — 1", "- Statut non renseigné — 1"],
        ),
    ],
)
def test_sales_agent_counts_orders_on_both_inclusive_boundaries(
    temporary_orders, tool_name, request_text, expected_breakdown
):
    model = Mock(spec=BaseChatModel)
    model.bind_tools.return_value.invoke.return_value = AIMessage(
        content="",
        tool_calls=[{
            "name": tool_name,
            "args": {"start_date": "2018-03-01", "end_date": "2018-03-31"},
            "id": "order-count",
        }],
    )
    messages = build_sales_agent(model).invoke({
        "messages": [HumanMessage(content=request_text)]
    })["messages"]

    answer = messages[-1].content
    assert "le nombre de commandes est de 4, tous statuts confondus" in answer
    assert [line for line in answer.splitlines() if line.startswith("- ")] == expected_breakdown


def test_sales_agent_compares_overlapping_periods_independently(temporary_orders):
    model = Mock(spec=BaseChatModel)
    model.bind_tools.return_value.invoke.return_value = AIMessage(
        content="",
        tool_calls=[{
            "name": "compare_order_counts",
            "args": {
                "first_start_date": "2018-03-01",
                "first_end_date": "2018-03-31",
                "second_start_date": "2018-03-31",
                "second_end_date": "2018-04-01",
            },
            "id": "order-comparison",
        }],
    )
    request = HumanMessage(content=(
        "Compare les commandes du 2018-03-01 au 2018-03-31 "
        "et du 2018-03-31 au 2018-04-01."
    ))

    messages = build_sales_agent(model).invoke({"messages": [request]})["messages"]

    answer = messages[-1].content
    assert "Du 2018-03-01 au 2018-03-31 — 4" in answer
    assert "Du 2018-03-31 au 2018-04-01 — 3" in answer
    assert "seconde période moins première) — -1" in answer
    assert "-25,00 %" in answer
