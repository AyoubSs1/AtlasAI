import json
from unittest.mock import Mock

import pytest
from groq import GroqError
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from app.agents.finance_agent import FINANCE_ERROR
from app.agents.supervisor_agent import RoutePlan, RouteTarget, build_supervisor_agent


@pytest.fixture
def model():
    return Mock(spec=BaseChatModel)


@pytest.fixture
def specialists():
    return {
        name: Mock(invoke=Mock(return_value={"messages": [AIMessage(content=name)]}))
        for name in ("customer", "sales", "finance", "document")
    }


def plan(*targets, status="route", share_period=False):
    return RoutePlan(
        status=status, tasks=[RouteTarget(agent=agent, excerpt=text) for agent, text in targets],
        share_period=share_period,
    )


def invoke(model, specialists, request, history=()):
    return build_supervisor_agent(model, specialists=specialists).invoke({
        "messages": [*history, HumanMessage(content=request)],
    })


@pytest.mark.parametrize("agent", ["customer", "sales", "finance", "document"])
def test_routes_to_one_specialist_and_exposes_only_its_final_answer(model, specialists, agent):
    question = "Ma demande complète   avec sa mise en forme."
    model.with_structured_output.return_value.invoke.return_value = plan((agent, "Ma demande"))
    specialists[agent].invoke.return_value = {"messages": [
        ToolMessage(content="raw private data", tool_call_id="internal"), AIMessage(content="Réponse finale."),
    ]}

    result = invoke(model, specialists, question)

    assert result["routes"] == [agent]
    assert result["status"] == "completed"
    assert result["sources"] == []
    assert len(result["messages"]) == 2
    assert result["messages"][-1].content == "Réponse finale."
    assert specialists[agent].invoke.call_args.args[0]["messages"][-1].content == question
    for name, specialist in specialists.items():
        assert specialist.invoke.call_count == (1 if name == agent else 0)


def test_reuses_customer_user_history_without_sending_prior_answers_to_the_router(model, specialists):
    question = "Et sa ville ?"
    earlier = HumanMessage(content="Consulte le client client-123.")
    model.with_structured_output.return_value.invoke.return_value = plan(("customer", question))

    invoke(model, specialists, question, history=[earlier, AIMessage(content="Données privées.")])

    routed = model.with_structured_output.return_value.invoke.call_args.args[0][-1]
    assert json.loads(routed.content) == {
        "current_request": question, "earlier_user_requests": [earlier.content],
    }
    received = specialists["customer"].invoke.call_args.args[0]["messages"]
    assert [message.content for message in received] == [earlier.content, question]


def test_combines_independent_answers_with_a_shared_period_in_request_order(model, specialists):
    model.with_structured_output.return_value.invoke.return_value = plan(
        ("finance", "quel montant total des paiements ?"),
        ("sales", "combien de commandes"),
        share_period=True,
    )

    result = invoke(
        model, specialists, "En mars 2018, combien de commandes et quel montant total des paiements ?"
    )

    assert result["routes"] == ["sales", "finance"]
    assert result["status"] == "completed"
    assert "**Commandes**\n\nsales\n\n**Paiements**\n\nfinance" in result["messages"][-1].text
    for agent in result["routes"]:
        received = specialists[agent].invoke.call_args.args[0]["messages"][-1].text
        assert received.endswith("Période demandée du 2018-03-01 au 2018-03-31.")


def test_does_not_replace_distinct_periods_with_a_shared_period(model, specialists):
    sales_text = "Combien de commandes en mars 2018"
    finance_text = "quel est le total des paiements en avril 2018 ?"
    model.with_structured_output.return_value.invoke.return_value = plan(
        ("sales", sales_text), ("finance", finance_text)
    )

    result = invoke(model, specialists, f"{sales_text} et {finance_text}")

    assert result["routes"] == ["sales", "finance"]
    assert specialists["sales"].invoke.call_args.args[0]["messages"][-1].text == sales_text
    assert specialists["finance"].invoke.call_args.args[0]["messages"][-1].text == finance_text


def test_recovers_a_single_letter_transcription_error_from_the_user_text(model, specialists):
    model.with_structured_output.return_value.invoke.return_value = plan(
        ("sales", "En mars 2018, combien de commandes"),
        ("finance", "quel est le montant total des paiments ?"),
        share_period=True,
    )

    result = invoke(
        model, specialists,
        "En mars 2018, combien de commandes et quel est le montant total des paiements ?",
    )

    assert result["routes"] == ["sales", "finance"]
    finance_text = specialists["finance"].invoke.call_args.args[0]["messages"][-1].text
    assert finance_text == "quel est le montant total des paiements ?\nPériode demandée du 2018-03-01 au 2018-03-31."


def test_preserves_document_citations_when_another_agent_fails(model, specialists, caplog):
    document_text = "Quel est le délai de retour dans la procédure ?"
    finance_text = "Donne le total des paiements en mars 2018."
    model.with_structured_output.return_value.invoke.return_value = plan(
        ("document", document_text), ("finance", finance_text)
    )
    sources = [{
        "source_id": "a", "source_name": "retours.pdf", "locator": "page 2", "quote": "Retour en 30 jours.",
    }]
    specialists["document"].invoke.return_value = {
        "messages": [AIMessage(content="« Retour en 30 jours. » [1]\n\n[1] retours.pdf, page 2")],
        "sources": sources,
    }
    specialists["finance"].invoke.side_effect = RuntimeError("private runtime data")

    result = invoke(model, specialists, f"{document_text} {finance_text}")

    assert result["routes"] == ["document", "finance"]
    assert result["status"] == "partial"
    assert result["sources"] == sources
    assert "retours.pdf, page 2" in result["messages"][-1].text
    assert FINANCE_ERROR in result["messages"][-1].text
    assert "RuntimeError" in caplog.text
    assert "private runtime data" not in caplog.text


@pytest.mark.parametrize(
    ("decision", "status"),
    [
        (plan(status="clarify"), "clarification"),
        (plan(status="unsupported"), "unsupported"),
        (plan(("sales", "Nombre de commandes"), ("finance", "en janvier 2099")), "clarification"),
        (plan(("sales", "Nombre de commandes en mars 2019"), ("finance", "total des paiements ?")), "clarification"),
        (plan(("sales", "Nombre de commandes"), ("sales", "en mars 2018")), "clarification"),
        (plan(("sales", "Nombre de commandes"), ("finance", "de commandes en mars")), "clarification"),
    ],
)
def test_ambiguous_or_invalid_plans_do_not_call_specialists(model, specialists, decision, status):
    model.with_structured_output.return_value.invoke.return_value = decision

    result = invoke(model, specialists, "Nombre de commandes en mars 2018 et total des paiements ?")

    assert result["status"] == status
    assert result["routes"] == result["sources"] == []
    for specialist in specialists.values():
        specialist.invoke.assert_not_called()


def test_router_failure_never_calls_a_specialist(model, specialists):
    model.with_structured_output.return_value.invoke.side_effect = GroqError("private provider data")

    result = invoke(model, specialists, "Quel est le total des paiements en mars 2018 ?")

    assert result["status"] == "error"
    assert result["routes"] == []
    assert "private provider data" not in result["messages"][-1].text
    for specialist in specialists.values():
        specialist.invoke.assert_not_called()


def test_all_specialist_failures_are_reported_as_an_error(model, specialists):
    model.with_structured_output.return_value.invoke.return_value = plan(("finance", "paiements"))
    specialists["finance"].invoke.return_value = {"messages": [AIMessage(content=FINANCE_ERROR)]}

    result = invoke(model, specialists, "Consulte les paiements.")

    assert result["status"] == "error"
    assert result["routes"] == ["finance"]
    assert result["messages"][-1].text == FINANCE_ERROR
