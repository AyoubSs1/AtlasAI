from typing import Literal, TypedDict

AgentName = Literal["customer", "sales", "finance", "document"]
SupervisorStatus = Literal["completed", "partial", "clarification", "unsupported", "error"]
MAX_HISTORY_MESSAGES = 6
MAX_QUESTION_CHARACTERS = 2_000


class DocumentCitation(TypedDict):
    source_id: str
    source_name: str
    locator: str
    quote: str
