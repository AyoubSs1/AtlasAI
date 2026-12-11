import json
import logging
from decimal import Decimal
from functools import partial
from typing import Annotated, Sequence, TypedDict

from groq import GroqError
from langchain_core.language_models import BaseChatModel, LanguageModelInput
from langchain_core.messages import (
    AIMessage,
    BaseMessage,
    HumanMessage,
    SystemMessage,
    ToolMessage,
)
from langchain_core.runnables import Runnable
from langchain_groq import ChatGroq
from langgraph.graph import END, START, StateGraph, add_messages
from langgraph.graph.state import CompiledStateGraph
from langgraph.prebuilt import ToolNode, tools_condition
from sqlalchemy.exc import SQLAlchemyError

from app.periods import period_arguments, requested_periods
from app.services.finance_service import PaymentComparison, PaymentPeriodTotal, PaymentSummary
from app.tools.finance_tools import compare_payment_totals, get_payment_summary

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are the AtlasAI Finance Agent. You analyze recorded Olist
payments by the purchase date of their orders, across all order statuses.
Use the allowed tool once, with the validated arguments verbatim, when it covers
the user's request and the dates match every period in the request.
- get_payment_summary reports totals, payment row counts, the average per order
  with a known amount, and the breakdown across all payment methods for one period.
  Example: "Quel est le montant total des paiements et sa répartition par mode en mars 2018 ?"
- compare_payment_totals compares overall recorded payment amounts across two periods.
  Example: "Compare les montants des paiements de mars 2018 et avril 2018."
Make no tool call for accounting revenue, actual cash settlements, net income,
margins, refunds, conversion into another currency, or a filter for a particular
method or order status. A named month represents the entire month only.
AtlasAI will present the actual tool result.
"""
PERIOD_HELP = (
    "Indiquez un mois et une année ou deux dates au format AAAA-MM-JJ. "
    "Pour comparer les paiements, indiquez deux périodes explicites."
)
FINANCE_HELP = (
    "Je peux calculer le montant des paiements enregistrés, la moyenne par commande "
    "et la répartition par mode, ou comparer les montants de deux périodes. "
    "Les périodes portent sur la date d’achat des commandes."
)
FINANCE_ERROR = "La consultation des paiements a échoué. Réessayez plus tard."
AMOUNT_UNIT = "Montants dans l’unité monétaire du jeu Olist."
FINANCE_TOOLS = (get_payment_summary, compare_payment_totals)


class FinanceState(TypedDict):
    messages: Annotated[Sequence[BaseMessage], add_messages]


def finance_agent(
    state: FinanceState, *, model: Runnable[LanguageModelInput, BaseMessage]
) -> FinanceState:
    request = next(
        (message for message in reversed(state["messages"]) if isinstance(message, HumanMessage)),
        None,
    )
    if request is None:
        return {"messages": [AIMessage(content=PERIOD_HELP)]}

    periods = requested_periods(request.text)
    if not periods:
        return {"messages": [AIMessage(content=PERIOD_HELP)]}

    expected_args = period_arguments(periods)
    allowed_name = get_payment_summary.name if len(periods) == 1 else compare_payment_totals.name
    prompt = SystemMessage(
        content=f"{SYSTEM_PROMPT}\nAllowed tool: {allowed_name}"
        f"\nValidated arguments: {json.dumps(expected_args)}"
    )
    try:
        decision = model.invoke([prompt, request])
    except GroqError as error:
        logger.warning("Finance request interpretation failed (%s)", type(error).__name__)
        return {"messages": [AIMessage(content=FINANCE_ERROR)]}

    if not isinstance(decision, AIMessage) or len(decision.tool_calls) != 1:
        return {"messages": [AIMessage(content=FINANCE_HELP)]}

    call = decision.tool_calls[0]
    if call["name"] != allowed_name or not call.get("id") or call["args"] != expected_args:
        logger.warning("Finance agent rejected an invalid tool call")
        return {"messages": [AIMessage(content=FINANCE_HELP)]}

    return {"messages": [AIMessage(content="", tool_calls=[call])]}


def _handle_database_error(error: SQLAlchemyError) -> str:
    logger.warning("Payment lookup failed (%s)", type(error).__name__)
    return FINANCE_ERROR


def _format_amount(value: str, *, signed: bool = False) -> str:
    amount = Decimal(value)
    sign = "+" if signed and amount > 0 else ""
    whole, cents = f"{amount if amount else abs(amount):,.2f}".split(".")
    whole = whole.replace(",", "\u202f")
    return f"{sign}{whole},{cents}"


def _format_period(period: PaymentPeriodTotal) -> str:
    return f"du {period['start_date']} au {period['end_date']} inclus"


def _format_summary(result: PaymentSummary) -> str:
    average = result["average_amount_per_order"]
    average_text = _format_amount(average) if average is not None else "indisponible"
    lines = [
        f"Paiements enregistrés pour les achats {_format_period(result)}, tous statuts confondus.",
        "",
        f"- Montant total renseigné — {_format_amount(result['total_amount'])}",
        f"- Lignes de paiement — {result['payment_count']}",
        f"- Commandes avec montant renseigné — {result['orders_with_amount']}",
        f"- Montant moyen par commande avec montant renseigné — {average_text}",
    ]
    if result["missing_amount_count"]:
        lines.append(f"- Lignes sans montant renseigné — {result['missing_amount_count']}")
    if result["by_method"]:
        lines.extend(["", "Répartition par mode de paiement", ""])
        for method in result["by_method"]:
            name = method["payment_type"] or "Mode non renseigné"
            lines.append(
                f"- {name} — {_format_amount(method['total_amount'])} "
                f"(lignes de paiement — {method['payment_count']})"
            )
    return "\n".join([*lines, "", AMOUNT_UNIT])


def _format_comparison(result: PaymentComparison) -> str:
    lines = ["Paiements enregistrés par période d’achat, tous statuts confondus", ""]
    for period in (result["first_period"], result["second_period"]):
        amount = _format_amount(period["total_amount"])
        missing = period["missing_amount_count"]
        detail = f" (lignes sans montant renseigné — {missing})" if missing else ""
        lines.append(f"- Achats {_format_period(period)} — {amount}{detail}")

    difference = _format_amount(result["difference"], signed=True)
    change = result["change_percent"]
    change_text = (
        f"Variation par rapport à la première période — {_format_amount(change, signed=True)} %."
        if change is not None
        else "Variation en pourcentage indisponible avec un premier montant à zéro."
    )
    return "\n".join([
        *lines, "", f"Écart de montant (seconde période moins première) — {difference}.",
        change_text, "", AMOUNT_UNIT,
    ])


def _present_payments(state: FinanceState) -> FinanceState:
    message = state["messages"][-1]
    assert isinstance(message, ToolMessage)
    if message.status == "error":
        return {"messages": [AIMessage(content=FINANCE_ERROR)]}

    result = json.loads(message.text)
    if message.name == compare_payment_totals.name:
        return {"messages": [AIMessage(content=_format_comparison(result))]}
    answer = _format_summary(result)
    return {"messages": [AIMessage(content=answer)]}


def build_finance_agent(model: BaseChatModel | None = None) -> CompiledStateGraph:
    """Build the Finance Agent with the configured Groq model or an injected model."""
    if model is None:
        model = ChatGroq(model="openai/gpt-oss-120b", temperature=0)

    graph = StateGraph(FinanceState)
    graph.add_node("finance_agent", partial(finance_agent, model=model.bind_tools(FINANCE_TOOLS)))
    graph.add_node("tools", ToolNode(FINANCE_TOOLS, handle_tool_errors=_handle_database_error))
    graph.add_node("present_payments", _present_payments)
    graph.add_edge(START, "finance_agent")
    graph.add_conditional_edges("finance_agent", tools_condition)
    graph.add_edge("tools", "present_payments")
    graph.add_edge("present_payments", END)
    return graph.compile()
