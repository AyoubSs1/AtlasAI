import json
import logging
import os
import re
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path
from secrets import compare_digest
from time import perf_counter
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import FastAPI, Request, Response, Security, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles
from groq import GroqError
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.runnables import Runnable
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.config import settings
from app.contracts import (
    MAX_HISTORY_MESSAGES,
    MAX_QUESTION_CHARACTERS,
    AgentName,
    DocumentCitation,
    SupervisorStatus,
)

logger = logging.getLogger(__name__)
access_logger = logging.getLogger("atlasai.access")
access_logger.setLevel(logging.INFO)
access_logger.propagate = False
if not access_logger.handlers:
    access_logger.addHandler(logging.StreamHandler())

bearer_scheme = HTTPBearer(auto_error=False, scheme_name="AtlasAIKey")
KEY_FORMAT = re.compile(r"[A-Za-z0-9_-]{32,}")

Question = Annotated[str, StringConstraints(
    strict=True, strip_whitespace=True, min_length=1, max_length=MAX_QUESTION_CHARACTERS,
)]
SERVICE_UNAVAILABLE = "Le service AtlasAI est temporairement indisponible. Réessayez plus tard."
INTERNAL_ERROR = "La demande n’a pas pu être traitée."
UNAUTHORIZED = "Une clé AtlasAI valide est requise."
WEB_DIR = Path(__file__).with_name("web")
WEB_POLICY = (
    "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
    "img-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
)


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: Question
    history: list[Question] = Field(default_factory=list, max_length=MAX_HISTORY_MESSAGES)


class ChatResponse(BaseModel):
    answer: str
    status: SupervisorStatus
    routes: list[AgentName]
    sources: list[DocumentCitation]


class ServiceConfigurationError(RuntimeError):
    pass


@lru_cache(maxsize=1)
def get_supervisor() -> Runnable:
    # Defer configuration so the process can answer liveness checks independently.
    try:
        from app.agents.supervisor_agent import build_supervisor_agent

        return build_supervisor_agent()
    except (ValueError, GroqError, SQLAlchemyError) as error:
        raise ServiceConfigurationError from error


def get_api_key() -> str | None:
    return os.getenv("ATLASAI_API_KEY")


def backend_ready() -> bool:
    if not (settings.DATABASE_URL and os.getenv("GROQ_API_KEY")):
        return False
    from app.database.connection import engine

    with engine.connect() as connection:
        return connection.execute(text("""
            SELECT to_regclass('customers') IS NOT NULL
               AND to_regclass('orders') IS NOT NULL
               AND to_regclass('order_payments') IS NOT NULL
        """)).scalar_one()


def _error_response(answer: str) -> ChatResponse:
    return ChatResponse(answer=answer, status="error", routes=[], sources=[])


def create_app(
    *,
    supervisor_factory: Callable[[], Runnable] = get_supervisor,
    api_key_provider: Callable[[], str | None] = get_api_key,
    readiness_check: Callable[[], bool] = backend_ready,
) -> FastAPI:
    app = FastAPI(title="AtlasAI", version="1.0.0")
    app.mount("/assets", StaticFiles(directory=WEB_DIR / "assets"), name="web-assets")

    def configured_key() -> str | None:
        key = api_key_provider()
        return key if key is not None and KEY_FORMAT.fullmatch(key) else None

    @app.middleware("http")
    async def record_request(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        request_id = uuid4().hex
        start = perf_counter()
        try:
            response = await call_next(request)
        except Exception as error:
            logger.error("HTTP handling failed (%s), request_id=%s", type(error).__name__, request_id)
            response = JSONResponse(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                content=_error_response(INTERNAL_ERROR).model_dump(),
                headers={"Cache-Control": "no-store"},
            )
        response.headers["X-Request-ID"] = request_id
        access_logger.info(json.dumps({
            "timestamp": datetime.now(UTC).isoformat(timespec="milliseconds"),
            "event": "http_request",
            "request_id": request_id,
            "method": request.method,
            "route": getattr(request.scope.get("route"), "path", "unmatched"),
            "http_status": response.status_code,
            "duration_ms": round((perf_counter() - start) * 1000, 2),
            "supervisor_status": getattr(request.state, "supervisor_status", None),
        }))
        return response

    @app.exception_handler(RequestValidationError)
    async def invalid_request(_request: Request, error: RequestValidationError) -> JSONResponse:
        details = [
            {key: item[key] for key in ("loc", "msg", "type")}
            for item in error.errors()
        ]
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content={"detail": details},
            headers={"Cache-Control": "no-store"},
        )

    @app.get("/", include_in_schema=False)
    def interface() -> FileResponse:
        return FileResponse(WEB_DIR / "index.html", headers={
            "Content-Security-Policy": WEB_POLICY,
            "Cache-Control": "no-cache",
        })

    @app.get("/health", summary="Vérifier que le serveur répond")
    def health() -> dict[str, Literal["ok"]]:
        return {"status": "ok"}

    @app.get("/ready", summary="Vérifier la configuration et PostgreSQL")
    def ready(response: Response) -> dict[str, Literal["ready", "unavailable"]]:
        response.headers["Cache-Control"] = "no-store"
        try:
            if configured_key() is not None and readiness_check():
                return {"status": "ready"}
        except (SQLAlchemyError, ValueError) as error:
            logger.warning("Readiness check failed (%s)", type(error).__name__)
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {"status": "unavailable"}

    @app.post(
        "/api/v1/chat",
        summary="Interroger les agents AtlasAI",
        responses={
            401: {"model": ChatResponse, "description": "Clé AtlasAI absente ou invalide"},
            500: {"model": ChatResponse, "description": "Erreur interne"},
            503: {"model": ChatResponse, "description": "Service indisponible"},
        },
    )
    def chat(
        body: ChatRequest,
        request: Request,
        response: Response,
        credentials: Annotated[HTTPAuthorizationCredentials | None, Security(bearer_scheme)],
    ) -> ChatResponse:
        response.headers["Cache-Control"] = "no-store"
        key = configured_key()
        if key is None:
            response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
            return _error_response(SERVICE_UNAVAILABLE)
        if credentials is None or not compare_digest(key.encode("ascii"), credentials.credentials.encode()):
            response.status_code = status.HTTP_401_UNAUTHORIZED
            response.headers["WWW-Authenticate"] = "Bearer"
            return _error_response(UNAUTHORIZED)

        request.state.supervisor_status = "error"
        messages = [HumanMessage(content=text) for text in (*body.history, body.question)]
        try:
            result = supervisor_factory().invoke({"messages": messages})
            answer = result["messages"][-1]
            if not isinstance(answer, AIMessage) or answer.tool_calls or not answer.text.strip():
                raise ValueError("Supervisor did not return a final answer")
            output = ChatResponse(
                answer=answer.text,
                status=result["status"],
                routes=result["routes"],
                sources=result["sources"],
            )
        except (ServiceConfigurationError, GroqError, SQLAlchemyError) as error:
            logger.warning("Chat service unavailable (%s)", type(error).__name__)
            response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
            return _error_response(SERVICE_UNAVAILABLE)
        except Exception as error:
            logger.error("Chat request failed (%s)", type(error).__name__)
            response.status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
            return _error_response(INTERNAL_ERROR)

        request.state.supervisor_status = output.status
        if output.status == "error":
            response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return output

    return app


app = create_app()
