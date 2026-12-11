from unittest.mock import Mock, patch

import pytest
from groq import GroqError
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from sqlalchemy.exc import OperationalError

from app.agents.sales_agent import build_sales_agent
from app.tools.sales_tools import compare_order_counts, count_orders, count_orders_by_status


@pytest.fixture
def model():
    return Mock(spec=BaseChatModel)


@pytest.fixture
def repository():
    with patch("app.tools.sales_tools.OrderRepository") as repository_class:
        yield repository_class.return_value


def decision(start_date, end_date, tool_name="count_orders"):
    return AIMessage(
        content="J’estime le nombre de commandes à 999.",
        tool_calls=[{
            "name": tool_name,
            "args": {"start_date": start_date, "end_date": end_date},
            "id": "order-count",
        }],
    )


def comparison_decision(first_start, first_end, second_start, second_end):
    return AIMessage(
        content="J’estime l’écart à 999.",
        tool_calls=[{
            "name": "compare_order_counts",
            "args": {
                "first_start_date": first_start,
                "first_end_date": first_end,
                "second_start_date": second_start,
                "second_end_date": second_end,
            },
            "id": "order-comparison",
        }],
    )


def invoke_sales(model, request):
    return build_sales_agent(model).invoke(
        {"messages": [HumanMessage(content=request)]}
    )["messages"]


@pytest.mark.parametrize(
    ("request_text", "start_date", "end_date", "count"),
    [
        ("Combien de commandes en février 2024 ?", "2024-02-01", "2024-02-29", 42),
        ("Nombre de commandes du 2018-03-10 au 2018-03-10 ?", "2018-03-10", "2018-03-10", 0),
    ],
)
def test_sales_agent_presents_observed_count(
    model, repository, request_text, start_date, end_date, count
):
    invoke_model = model.bind_tools.return_value.invoke
    invoke_model.return_value = decision(start_date, end_date)
    repository.count_by_purchase_period.return_value = count

    messages = invoke_sales(model, request_text)

    model.bind_tools.assert_called_once_with((count_orders, count_orders_by_status, compare_order_counts))
    invoke_model.assert_called_once()
    repository.count_by_purchase_period.assert_called_once()
    assert isinstance(messages[-2], ToolMessage)
    assert messages[1].content == ""
    assert f"Du {start_date} au {end_date} inclus" in messages[-1].content
    assert f"le nombre de commandes est de {count}" in messages[-1].content
    assert "999" not in messages[-1].content


@pytest.mark.parametrize(
    ("rows", "total", "expected_lines"),
    [
        ([("delivered", 7), ("canceled", 2), (None, 1)], 10,
         ["- delivered — 7", "- canceled — 2", "- Statut non renseigné — 1"]),
        ([], 0, []),
    ],
)
def test_sales_agent_presents_status_breakdown(model, repository, rows, total, expected_lines):
    model.bind_tools.return_value.invoke.return_value = decision(
        "2018-03-01", "2018-03-31", "count_orders_by_status"
    )
    repository.count_by_status.return_value = rows

    messages = invoke_sales(model, "Donne le total et la répartition par statut pour mars 2018.")

    repository.count_by_status.assert_called_once()
    repository.count_by_purchase_period.assert_not_called()
    assert messages[-2].name == "count_orders_by_status"
    assert f"le nombre de commandes est de {total}" in messages[-1].content
    assert "999" not in messages[-1].content
    lines = messages[-1].content.splitlines()
    assert [line for line in lines if line.startswith("- ")] == expected_lines


@pytest.mark.parametrize(
    ("request_text", "dates", "counts", "expected_difference", "expected_change"),
    [
        (
            "Compare les commandes d’avril 2018 et de mars 2018.",
            ("2018-04-01", "2018-04-30", "2018-03-01", "2018-03-31"),
            (10, 15), "+5", "+50,00 %",
        ),
        (
            "Compare mars 2018 à la période du 2018-04-01 au 2018-04-14.",
            ("2018-03-01", "2018-03-31", "2018-04-01", "2018-04-14"),
            (0, 3), "+3", "Variation en pourcentage indisponible",
        ),
    ],
)
def test_sales_agent_presents_order_comparison(
    model, repository, request_text, dates, counts, expected_difference, expected_change
):
    model.bind_tools.return_value.invoke.return_value = comparison_decision(*dates)
    repository.count_by_purchase_periods.return_value = counts

    messages = invoke_sales(model, request_text)

    repository.count_by_purchase_periods.assert_called_once()
    repository.count_by_purchase_period.assert_not_called()
    assert messages[-2].name == "compare_order_counts"
    answer = messages[-1].content
    assert f"Du {dates[0]} au {dates[1]} — {counts[0]}" in answer
    assert f"Du {dates[2]} au {dates[3]} — {counts[1]}" in answer
    assert f"seconde période moins première) — {expected_difference}" in answer
    assert expected_change in answer
    assert "999" not in answer


@pytest.mark.parametrize(
    "request_text",
    [
        "Combien de commandes ?",
        "Combien de commandes du 1er au 15 mars 2018 ?",
        "Combien de commandes du 2018-02-29 au 2018-03-02 ?",
        "Combien de commandes du 2018-03-20 au 2018-03-02 ?",
        "Compare janvier 2018, février 2018 et mars 2018.",
        "Compare du 2018-03-01 au 2018-03-31 à la période commençant le 2018-04-01.",
    ],
)
def test_sales_agent_requests_unambiguous_period(model, repository, request_text):
    messages = invoke_sales(model, request_text)

    model.bind_tools.return_value.invoke.assert_not_called()
    repository.count_by_purchase_period.assert_not_called()
    repository.count_by_purchase_periods.assert_not_called()
    assert "indiquez un mois et une année" in messages[-1].content


@pytest.mark.parametrize(
    ("request_text", "model_decision"),
    [
        ("Quel chiffre d’affaires en mars 2018 ?", AIMessage(content="999 euros")),
        ("Combien de commandes en mars 2018 ?", decision("2018-04-01", "2018-04-30")),
        (
            "Répartition par statut pour mars 2018 ?",
            decision("2018-04-01", "2018-04-30", "count_orders_by_status"),
        ),
        ("Combien de commandes en mars 2018 ?", decision("2018-03-01", "2018-03-31", "other_tool")),
        (
            "Compare les commandes de mars 2018 et avril 2018.",
            comparison_decision("2018-04-01", "2018-04-30", "2018-03-01", "2018-03-31"),
        ),
        (
            "Compare les commandes de mars 2018 et avril 2018.",
            decision("2018-03-01", "2018-03-31"),
        ),
    ],
)
def test_sales_agent_rejects_unsupported_or_changed_lookup(
    model, repository, request_text, model_decision
):
    model.bind_tools.return_value.invoke.return_value = model_decision

    messages = invoke_sales(model, request_text)

    repository.count_by_purchase_period.assert_not_called()
    repository.count_by_status.assert_not_called()
    repository.count_by_purchase_periods.assert_not_called()
    assert "nombre total de commandes" in messages[-1].content
    assert "999" not in messages[-1].content


def test_sales_agent_handles_database_error(model, repository, caplog):
    model.bind_tools.return_value.invoke.return_value = decision("2018-03-01", "2018-03-31")
    repository.count_by_purchase_period.side_effect = OperationalError(
        "SELECT count(*)", {}, Exception("connection details")
    )

    messages = invoke_sales(model, "Combien de commandes en mars 2018 ?")

    assert messages[-2].status == "error"
    assert "Réessayez plus tard" in messages[-1].content
    assert "OperationalError" in caplog.text
    assert "connection details" not in caplog.text


def test_sales_agent_handles_provider_error(model, repository):
    model.bind_tools.return_value.invoke.side_effect = GroqError("provider details")

    messages = invoke_sales(model, "Combien de commandes en mars 2018 ?")

    repository.count_by_purchase_period.assert_not_called()
    assert "Réessayez plus tard" in messages[-1].content
