from unittest.mock import Mock, patch

import pytest
from groq import GroqError
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from sqlalchemy.exc import OperationalError

from app.agents.customer_agent import build_customer_agent
from app.database.models.customer import Customer
from app.tools.customer_tools import get_customer


@pytest.fixture
def model():
    return Mock(spec=BaseChatModel)


@pytest.fixture
def service():
    with patch("app.tools.customer_tools.CustomerService") as service_class:
        yield service_class.return_value


def lookup_decision(customer_id, *, tool_name="get_customer"):
    return AIMessage(
        content="Le client habite à Paris.",
        tool_calls=[
            {"name": tool_name, "args": {"customer_id": customer_id}, "id": "lookup"}
        ],
    )


def test_agent_presents_only_tool_data(model, service):
    decision = model.bind_tools.return_value.invoke
    decision.return_value = lookup_decision("client-123")
    service.get_customer.return_value = Customer(
        customer_id="client-123", customer_city="franca", customer_state="SP"
    )

    messages = build_customer_agent(model).invoke(
        {"messages": [HumanMessage(content="Où se trouve le client client-123 ?")]}
    )["messages"]

    model.bind_tools.assert_called_once_with([get_customer])
    decision.assert_called_once()
    service.get_customer.assert_called_once_with(customer_id="client-123")
    assert isinstance(messages[-2], ToolMessage)
    assert messages[1].content == ""
    assert "Ville — franca" in messages[-1].content
    assert "État — SP" in messages[-1].content
    assert "Identifiant unique — non renseigné" in messages[-1].content
    assert "Paris" not in messages[-1].content


def test_agent_reports_missing_customer(model, service):
    model.bind_tools.return_value.invoke.return_value = lookup_decision("client-absent")
    service.get_customer.return_value = None

    messages = build_customer_agent(model).invoke(
        {"messages": [HumanMessage(content="Cherche le client client-absent.")]}
    )["messages"]

    assert "Aucun client trouvé" in messages[-1].content
    assert "client-absent" in messages[-1].content


def test_agent_reports_multiple_lookups_in_call_order(model, service):
    first = lookup_decision("client-123").tool_calls[0]
    second = {**lookup_decision("client-456").tool_calls[0], "id": "second-lookup"}
    model.bind_tools.return_value.invoke.return_value = AIMessage(
        content="", tool_calls=[first, second]
    )
    customers = {"client-123": Customer(customer_id="client-123", customer_city="franca")}
    service.get_customer.side_effect = lambda customer_id: customers.get(customer_id)

    messages = build_customer_agent(model).invoke(
        {"messages": [HumanMessage(content="Cherche les clients client-123 et client-456.")]}
    )["messages"]

    first_result, second_result = messages[-1].content.split("\n\n")
    assert first_result.startswith("Client client-123\n")
    assert "Aucun client trouvé" in second_result
    assert "client-456" in second_result


@pytest.mark.parametrize(
    ("request_text", "decision"),
    [
        ("Où se trouve ce client ?", AIMessage(content="Il habite à Paris.")),
        ("Quel est le chiffre d’affaires ?", AIMessage(content="100 €")),
        ("Où se trouve le client client-123 ?", lookup_decision("client-999")),
        ("Où se trouve le client client-1234 ?", lookup_decision("client-123")),
        ("Cherche client-123.", lookup_decision("client-123", tool_name="other_tool")),
        ("Cherche 123.", lookup_decision(123)),
    ],
)
def test_agent_explains_supported_lookup_without_calling_tool(
    model, service, request_text, decision
):
    model.bind_tools.return_value.invoke.return_value = decision

    messages = build_customer_agent(model).invoke(
        {"messages": [HumanMessage(content=request_text)]}
    )["messages"]

    service.get_customer.assert_not_called()
    assert len(messages) == 2
    assert "Indiquez son identifiant customer_id" in messages[-1].content


def test_agent_can_reuse_an_id_from_a_previous_user_message(model, service):
    invoke_model = model.bind_tools.return_value.invoke
    invoke_model.return_value = lookup_decision("client-123")
    service.get_customer.return_value = None
    original_request = HumanMessage(content="Cherche le client client-123.")
    follow_up = HumanMessage(content="Et sa ville ?")

    messages = build_customer_agent(model).invoke(
        {
            "messages": [
                original_request,
                lookup_decision("client-123"),
                ToolMessage(content="Données du client", tool_call_id="lookup"),
                AIMessage(content="Un précédent résultat client."),
                follow_up,
            ]
        }
    )["messages"]

    assert invoke_model.call_args.args[0][1:] == [original_request, follow_up]
    service.get_customer.assert_called_once_with(customer_id="client-123")
    assert "Aucun client trouvé" in messages[-1].content


def test_agent_handles_database_failure(model, service, caplog):
    model.bind_tools.return_value.invoke.return_value = lookup_decision("client-123")
    service.get_customer.side_effect = OperationalError(
        "SELECT customer_id", {}, Exception("connection details")
    )

    messages = build_customer_agent(model).invoke(
        {"messages": [HumanMessage(content="Cherche le client client-123.")]}
    )["messages"]

    assert messages[-2].status == "error"
    assert "Réessayez plus tard" in messages[-1].content
    assert "connection details" not in messages[-2].content
    assert "OperationalError" in caplog.text
    assert "connection details" not in caplog.text


def test_agent_handles_model_failure(model, service, caplog):
    model.bind_tools.return_value.invoke.side_effect = GroqError("provider details")

    messages = build_customer_agent(model).invoke(
        {"messages": [HumanMessage(content="Cherche le client client-123.")]}
    )["messages"]

    service.get_customer.assert_not_called()
    assert "Réessayez plus tard" in messages[-1].content
    assert "provider details" not in messages[-1].content
    assert "GroqError" in caplog.text
    assert "provider details" not in caplog.text
