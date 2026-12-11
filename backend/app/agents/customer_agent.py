import json
import logging
import re
from functools import partial
from typing import Annotated, Sequence, TypedDict

from groq import GroqError
from langchain_core.language_models import BaseChatModel, LanguageModelInput
from langchain_core.messages import (
    AIMessage,
    BaseMessage,
    HumanMessage,
    SystemMessage,
    ToolCall,
    ToolMessage,
)
from langchain_core.runnables import Runnable
from langchain_groq import ChatGroq
from langgraph.graph import END, START, StateGraph, add_messages
from langgraph.graph.state import CompiledStateGraph
from langgraph.prebuilt import ToolNode, tools_condition
from sqlalchemy.exc import SQLAlchemyError

from app.tools.customer_tools import get_customer

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are the Customer Agent of AtlasAI, an AI business operations platform.

Understand the latest user request in its conversation context. Call get_customer
when it asks for available information about a specific customer and the user
has provided that customer's exact customer_id. A follow-up may refer to a
customer_id in an earlier user message. Never guess an ID or substitute a
customer_unique_id, an order ID, a name, or a city for a customer_id.

The lookup returns the customer ID, unique ID, city, state, and postal code prefix.
For an unsupported request or a missing customer_id, make no tool call. AtlasAI
will present the lookup result or explain the information available from this tool.
"""

LOOKUP_HELP = (
    "Je peux consulter l’identifiant unique, la ville, l’État et le préfixe du "
    "code postal d’un client. Indiquez son identifiant customer_id pour lancer "
    "une recherche."
)
LOOKUP_ERROR = "La consultation des données clients a échoué. Réessayez plus tard."


class AgentState(TypedDict):
    messages: Annotated[Sequence[BaseMessage], add_messages]


def _is_valid_lookup(call: ToolCall, user_text: str) -> bool:
    if call["name"] != get_customer.name or not call.get("id"):
        return False
    if call["args"].keys() != {"customer_id"}:
        return False

    customer_id = call["args"]["customer_id"]
    if not isinstance(customer_id, str) or not 1 <= len(customer_id) <= 50:
        return False
    if customer_id != customer_id.strip():
        return False

    pattern = rf"(?<![\w-]){re.escape(customer_id)}(?![\w-])"
    return re.search(pattern, user_text) is not None


def customer_agent(
    state: AgentState, *, model: Runnable[LanguageModelInput, BaseMessage]
) -> AgentState:
    user_messages = [m for m in state["messages"] if isinstance(m, HumanMessage)]
    if not user_messages:
        return {"messages": [AIMessage(content=LOOKUP_HELP)]}

    try:
        decision = model.invoke([SystemMessage(content=SYSTEM_PROMPT), *user_messages])
    except GroqError as error:
        logger.warning(
            "Customer request interpretation failed (%s)", type(error).__name__
        )
        return {"messages": [AIMessage(content=LOOKUP_ERROR)]}

    if not isinstance(decision, AIMessage) or not decision.tool_calls:
        return {"messages": [AIMessage(content=LOOKUP_HELP)]}

    user_text = "\n".join(message.text for message in user_messages)
    if not all(_is_valid_lookup(call, user_text) for call in decision.tool_calls):
        logger.warning("Customer lookup rejected an invalid tool call")
        return {"messages": [AIMessage(content=LOOKUP_HELP)]}

    return {"messages": [AIMessage(content="", tool_calls=decision.tool_calls)]}


def _handle_database_error(error: SQLAlchemyError) -> str:
    logger.warning("Customer database lookup failed (%s)", type(error).__name__)
    return LOOKUP_ERROR


def _format_customer_result(message: ToolMessage) -> str:
    if message.status == "error":
        return LOOKUP_ERROR

    result = json.loads(message.text)
    if not result["found"]:
        return f"Aucun client trouvé pour l’identifiant {result['customer_id']}."

    fields = (
        ("Identifiant unique", "customer_unique_id"),
        ("Ville", "customer_city"),
        ("État", "customer_state"),
        ("Préfixe du code postal", "customer_zip_code_prefix"),
    )
    lines = [f"Client {result['customer_id']}"]
    for label, key in fields:
        value = result[key] if result[key] is not None else "non renseigné"
        lines.append(f"- {label} — {value}")
    return "\n".join(lines)


def _present_results(state: AgentState) -> AgentState:
    results = []
    for message in reversed(state["messages"]):
        if not isinstance(message, ToolMessage):
            break
        results.append(_format_customer_result(message))

    return {"messages": [AIMessage(content="\n\n".join(reversed(results)))]}


def build_customer_agent(model: BaseChatModel | None = None) -> CompiledStateGraph:
    """Build the Customer Agent with the configured Groq model or an injected model."""
    if model is None:
        model = ChatGroq(model="openai/gpt-oss-120b", temperature=0)

    tools = [get_customer]
    graph = StateGraph(AgentState)
    graph.add_node(
        "customer_agent", partial(customer_agent, model=model.bind_tools(tools))
    )
    graph.add_node("tools", ToolNode(tools, handle_tool_errors=_handle_database_error))
    graph.add_node("present_results", _present_results)
    graph.add_edge(START, "customer_agent")
    graph.add_conditional_edges("customer_agent", tools_condition)
    graph.add_edge("tools", "present_results")
    graph.add_edge("present_results", END)
    return graph.compile()
