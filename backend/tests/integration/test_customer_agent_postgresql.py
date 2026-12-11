from unittest.mock import Mock

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage
from sqlalchemy import select

from app.agents.customer_agent import build_customer_agent
from app.database.models.customer import Customer
from app.database.session import SessionLocal


def test_customer_agent_reads_customer_from_postgresql():
    with SessionLocal() as session:
        customer = session.scalars(select(Customer).limit(1)).one_or_none()
        assert customer is not None, "La table customers est vide"

    model = Mock(spec=BaseChatModel)
    model.bind_tools.return_value.invoke.return_value = AIMessage(
        content="",
        tool_calls=[
            {
                "name": "get_customer",
                "args": {"customer_id": customer.customer_id},
                "id": "lookup",
            }
        ],
    )

    messages = build_customer_agent(model).invoke(
        {"messages": [HumanMessage(content=f"Cherche le client {customer.customer_id}.")]}
    )["messages"]

    assert messages[-1].content.startswith(f"Client {customer.customer_id}\n")
    city = (
        customer.customer_city if customer.customer_city is not None else "non renseigné"
    )
    assert f"Ville — {city}" in messages[-1].content
