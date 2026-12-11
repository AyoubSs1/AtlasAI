import json
import logging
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
from app.services.sales_service import OrderCountComparison, StatusCount
from app.tools.sales_tools import compare_order_counts, count_orders, count_orders_by_status

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are the AtlasAI Sales Agent. You can count placed orders
in one inclusive period or compare volumes across two inclusive periods. Choose
exactly one allowed tool for supported requests:
- compare_order_counts is for overall order volumes across two periods. Keep the
  order of the periods supplied in the validated arguments.
  Example: "Compare les volumes de commandes de mars 2018 et avril 2018."
- count_orders_by_status is required for any requested breakdown by order status.
  It returns the overall total too, so always use this tool when both are requested.
  Example: "Quel est le total et la répartition des commandes par statut en mars 2018 ?"
- count_orders returns only the overall total. Use it when only the total is requested.
  Example: "Combien de commandes en mars 2018 ?"
Use the validated arguments verbatim. Make no tool call for monetary values,
orders filtered to particular statuses, grouping by other dimensions, comparisons
by status, or when the validated dates do not match every requested period.
A named month is a full period only when the user requests the entire month.
AtlasAI will present the actual tool result.
"""
PERIOD_HELP = (
    "Pour compter les commandes, indiquez un mois et une année (mars 2018) "
    "ou deux dates au format AAAA-MM-JJ, dans l’ordre chronologique. "
    "Pour comparer les volumes, indiquez deux périodes explicites."
)
SALES_HELP = (
    "Je peux fournir le nombre total de commandes sur une période, "
    "le détailler par statut ou le comparer entre deux périodes explicites."
)
SALES_ERROR = "La consultation des commandes a échoué. Réessayez plus tard."
SALES_TOOLS = (count_orders, count_orders_by_status, compare_order_counts)


class SalesState(TypedDict):
    messages: Annotated[Sequence[BaseMessage], add_messages]


def sales_agent(
    state: SalesState, *, model: Runnable[LanguageModelInput, BaseMessage]
) -> SalesState:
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
    allowed_names = (
        (count_orders.name, count_orders_by_status.name)
        if len(periods) == 1
        else (compare_order_counts.name,)
    )

    prompt = SystemMessage(
        content=f"{SYSTEM_PROMPT}\nAllowed tools: {', '.join(allowed_names)}"
        f"\nValidated arguments: {json.dumps(expected_args)}"
    )
    try:
        decision = model.invoke([prompt, request])
    except GroqError as error:
        logger.warning("Sales request interpretation failed (%s)", type(error).__name__)
        return {"messages": [AIMessage(content=SALES_ERROR)]}

    if not isinstance(decision, AIMessage) or len(decision.tool_calls) != 1:
        return {"messages": [AIMessage(content=SALES_HELP)]}

    call = decision.tool_calls[0]
    if (
        call["name"] not in allowed_names
        or not call.get("id")
        or call["args"] != expected_args
    ):
        logger.warning("Sales agent rejected an invalid tool call")
        return {"messages": [AIMessage(content=SALES_HELP)]}

    return {"messages": [AIMessage(content="", tool_calls=[call])]}


def _handle_database_error(error: SQLAlchemyError) -> str:
    logger.warning("Order count failed (%s)", type(error).__name__)
    return SALES_ERROR


def _format_status_count(row: StatusCount) -> str:
    status = row["status"] if row["status"] is not None else "Statut non renseigné"
    return f"- {status} — {row['order_count']}"


def _format_order_comparison(result: OrderCountComparison) -> str:
    first, second = result["first_period"], result["second_period"]
    difference = result["difference"]
    signed_difference = f"{difference:+d}" if difference else "0"
    change = result["change_percent"]
    if change is None:
        change_text = "Variation en pourcentage indisponible avec une première période à zéro."
    else:
        percent = (f"{change:+.2f}" if change else "0.00").replace(".", ",")
        change_text = f"Variation par rapport à la première période — {percent} %."

    return (
        "Commandes tous statuts confondus, dates incluses\n\n"
        f"- Du {first['start_date']} au {first['end_date']} — {first['order_count']}\n"
        f"- Du {second['start_date']} au {second['end_date']} — {second['order_count']}\n\n"
        f"Écart en nombre de commandes (seconde période moins première) — {signed_difference}.\n"
        f"{change_text}"
    )


def _present_order_count(state: SalesState) -> SalesState:
    message = state["messages"][-1]
    assert isinstance(message, ToolMessage)
    if message.status == "error":
        return {"messages": [AIMessage(content=SALES_ERROR)]}

    result = json.loads(message.text)
    if message.name == compare_order_counts.name:
        return {"messages": [AIMessage(content=_format_order_comparison(result))]}

    answer = (
        f"Du {result['start_date']} au {result['end_date']} inclus, le nombre de "
        f"commandes est de {result['order_count']}, tous statuts confondus."
    )
    if message.name == count_orders_by_status.name and result["by_status"]:
        breakdown = "\n".join(_format_status_count(row) for row in result["by_status"])
        answer = f"{answer}\n\nRépartition par statut\n\n{breakdown}"
    return {"messages": [AIMessage(content=answer)]}


def build_sales_agent(model: BaseChatModel | None = None) -> CompiledStateGraph:
    """Build the Sales Agent with the configured Groq model or an injected model."""
    if model is None:
        model = ChatGroq(model="openai/gpt-oss-120b", temperature=0)

    graph = StateGraph(SalesState)
    graph.add_node("sales_agent", partial(sales_agent, model=model.bind_tools(SALES_TOOLS)))
    graph.add_node("tools", ToolNode(SALES_TOOLS, handle_tool_errors=_handle_database_error))
    graph.add_node("present_order_count", _present_order_count)
    graph.add_edge(START, "sales_agent")
    graph.add_conditional_edges("sales_agent", tools_condition)
    graph.add_edge("tools", "present_order_count")
    graph.add_edge("present_order_count", END)
    return graph.compile()
