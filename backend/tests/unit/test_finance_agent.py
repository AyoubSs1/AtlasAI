from decimal import Decimal
from unittest.mock import Mock, patch

import pytest
from groq import GroqError
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage
from sqlalchemy.exc import OperationalError

from app.agents.finance_agent import build_finance_agent
from app.repositories.payment_repository import PaymentAggregate, PaymentPeriodAmount
from app.tools.finance_tools import compare_payment_totals, get_payment_summary


@pytest.fixture
def model():
    return Mock(spec=BaseChatModel)


@pytest.fixture
def repository():
    with patch("app.tools.finance_tools.PaymentRepository") as repository_class:
        yield repository_class.return_value


def decision(tool_name, **args):
    return AIMessage(
        content="Le montant est estimé à 999999.",
        tool_calls=[{"name": tool_name, "args": args, "id": "finance-lookup"}],
    )


def invoke_finance(model, request):
    return build_finance_agent(model).invoke(
        {"messages": [HumanMessage(content=request)]}
    )["messages"]


def test_finance_agent_presents_recorded_amounts_only(model, repository):
    model.bind_tools.return_value.invoke.return_value = decision(
        "get_payment_summary", start_date="2018-03-01", end_date="2018-03-31"
    )
    repository.summarize_by_purchase_period.return_value = [
        PaymentAggregate(None, Decimal("1234.12"), 3, 1, 2),
        PaymentAggregate("boleto", Decimal("1234.12"), 2, 0, 2),
        PaymentAggregate(None, None, 1, 1, 0),
    ]

    messages = invoke_finance(model, "Quel est le montant des paiements par mode en mars 2018 ?")

    model.bind_tools.assert_called_once_with((get_payment_summary, compare_payment_totals))
    model.bind_tools.return_value.invoke.assert_called_once()
    assert messages[-2].name == "get_payment_summary"
    assert messages[1].content == ""
    answer = messages[-1].content
    assert "Montant total renseigné — 1\u202f234,12" in answer
    assert "Montant moyen par commande avec montant renseigné — 617,06" in answer
    assert "boleto — 1\u202f234,12" in answer
    assert "Mode non renseigné — 0,00" in answer
    assert "Lignes sans montant renseigné — 1" in answer
    assert "999999" not in answer


def test_finance_agent_explains_undefined_percent_when_first_period_is_zero(model, repository):
    model.bind_tools.return_value.invoke.return_value = decision(
        "compare_payment_totals",
        first_start_date="2018-03-01", first_end_date="2018-03-31",
        second_start_date="2018-04-01", second_end_date="2018-04-30",
    )
    repository.compare_by_purchase_periods.return_value = (
        PaymentPeriodAmount(None, 0), PaymentPeriodAmount(Decimal("67.20"), 0)
    )

    messages = invoke_finance(model, "Compare les paiements de mars 2018 et avril 2018.")

    assert messages[-2].name == "compare_payment_totals"
    assert "seconde période moins première) — +67,20" in messages[-1].content
    assert "Variation en pourcentage indisponible" in messages[-1].content


@pytest.mark.parametrize(
    "request_text", ["Quel est le total des paiements ?", "Paiements du 1er au 15 mars 2018 ?"]
)
def test_finance_agent_asks_for_an_explicit_period(model, repository, request_text):
    messages = invoke_finance(model, request_text)

    model.bind_tools.return_value.invoke.assert_not_called()
    repository.summarize_by_purchase_period.assert_not_called()
    assert "Indiquez un mois et une année" in messages[-1].content


@pytest.mark.parametrize(
    ("request_text", "response"),
    [
        ("Quel est le bénéfice net en mars 2018 ?", AIMessage(content="999999")),
        (
            "Quel est le total des paiements en mars 2018 ?",
            decision("get_payment_summary", start_date="2018-04-01", end_date="2018-04-30"),
        ),
        (
            "Compare les paiements de mars 2018 et avril 2018.",
            decision("get_payment_summary", start_date="2018-03-01", end_date="2018-03-31"),
        ),
    ],
)
def test_finance_agent_discards_unsupported_or_changed_requests(model, repository, request_text, response):
    model.bind_tools.return_value.invoke.return_value = response

    messages = invoke_finance(model, request_text)

    repository.summarize_by_purchase_period.assert_not_called()
    repository.compare_by_purchase_periods.assert_not_called()
    assert "Je peux calculer le montant des paiements enregistrés" in messages[-1].content
    assert "999999" not in messages[-1].content


def test_finance_agent_reports_groq_failure(model, repository):
    model.bind_tools.return_value.invoke.side_effect = GroqError("provider details")

    messages = invoke_finance(model, "Montant total des paiements en mars 2018 ?")

    repository.summarize_by_purchase_period.assert_not_called()
    assert "Réessayez plus tard" in messages[-1].content
    assert "provider details" not in messages[-1].content


def test_finance_agent_reports_database_failure(model, repository, caplog):
    model.bind_tools.return_value.invoke.return_value = decision(
        "get_payment_summary", start_date="2018-03-01", end_date="2018-03-31"
    )
    repository.summarize_by_purchase_period.side_effect = OperationalError(
        "SELECT SUM(payment_value)", {}, Exception("connection details")
    )

    messages = invoke_finance(model, "Montant total des paiements en mars 2018 ?")

    assert messages[-2].status == "error"
    assert "Réessayez plus tard" in messages[-1].content
    assert "OperationalError" in caplog.text
    assert "connection details" not in caplog.text
