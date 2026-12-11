from datetime import datetime
from unittest.mock import Mock, patch

import pytest
from fastapi.testclient import TestClient
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage
from sqlalchemy import insert, text
from sqlalchemy.orm import Session

from app.agents.sales_agent import build_sales_agent
from app.agents.supervisor_agent import RoutePlan, RouteTarget, build_supervisor_agent
from app.database.connection import engine
from app.database.models.order import Order
from app.main import create_app


@pytest.mark.parametrize("via_http", [False, True])
def test_supervisor_routes_to_sales_graph_and_returns_postgresql_total(via_http):
    sales_model = Mock(spec=BaseChatModel)
    sales_model.bind_tools.return_value.invoke.return_value = AIMessage(content="", tool_calls=[{
        "name": "count_orders",
        "args": {"start_date": "2018-03-01", "end_date": "2018-03-31"},
        "id": "count-orders",
    }])
    router_model = Mock(spec=BaseChatModel)
    question = "Combien de commandes en mars 2018 ?"
    router_model.with_structured_output.return_value.invoke.return_value = RoutePlan(
        status="route", tasks=[RouteTarget(agent="sales", excerpt=question)], share_period=False,
    )
    specialists = {
        "customer": Mock(), "sales": build_sales_agent(sales_model),
        "finance": Mock(), "document": Mock(),
    }
    supervisor = build_supervisor_agent(router_model, specialists=specialists)
    orders = [
        ("outside", datetime(2018, 4, 1)), ("first", datetime(2018, 3, 1)),
        ("last", datetime(2018, 3, 31, 23, 59, 59, 999999)),
    ]
    with engine.begin() as connection:
        connection.execute(text("CREATE TEMP TABLE orders (LIKE orders) ON COMMIT DROP"))
        connection.execute(insert(Order), [
            {"order_id": order_id, "customer_id": "test", "order_purchase_timestamp": purchase}
            for order_id, purchase in orders
        ])
        with patch("app.tools.sales_tools.SessionLocal", return_value=Session(bind=connection)):
            if via_http:
                key = "a" * 43
                client = TestClient(
                    create_app(supervisor_factory=lambda: supervisor, api_key_provider=lambda: key),
                    headers={"Authorization": f"Bearer {key}"},
                )
                response = client.post("/api/v1/chat", json={"question": question})
                assert response.status_code == 200
                result = response.json()
                answer = result["answer"]
            else:
                result = supervisor.invoke({"messages": [HumanMessage(content=question)]})
                assert len(result["messages"]) == 2
                answer = result["messages"][-1].text

    assert result["routes"] == ["sales"]
    assert result["status"] == "completed"
    assert result["sources"] == []
    assert "le nombre de commandes est de 2" in answer
    for agent in ("customer", "finance", "document"):
        specialists[agent].invoke.assert_not_called()
