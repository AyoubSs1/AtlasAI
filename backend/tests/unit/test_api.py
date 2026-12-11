import json
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from groq import GroqError
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from sqlalchemy.exc import OperationalError

from app.main import ServiceConfigurationError, access_logger, create_app

TEST_KEY = "a" * 43


@pytest.fixture
def api():
    graph = Mock()
    factory = Mock(return_value=graph)
    app = create_app(supervisor_factory=factory, api_key_provider=lambda: TEST_KEY)
    client = TestClient(app, headers={"Authorization": f"Bearer {TEST_KEY}"})
    return client, factory, graph


def test_health_and_openapi_are_available_without_loading_supervisor(api):
    client, factory, _ = api

    assert client.get("/health").json() == {"status": "ok"}
    api_description = client.get("/openapi.json").json()
    responses = api_description["paths"]["/api/v1/chat"]["post"]["responses"]
    assert {"200", "401", "422", "500", "503"} <= responses.keys()
    assert api_description["paths"]["/api/v1/chat"]["post"]["security"] == [{"AtlasAIKey": []}]
    factory.assert_not_called()


def test_web_interface_serves_html_and_static_assets_without_loading_supervisor(api):
    client, factory, _ = api

    page = client.get("/")

    assert page.status_code == 200
    assert "Assistant AtlasAI" in page.text
    assert TEST_KEY not in page.text
    assert "connect-src 'self'" in page.headers["content-security-policy"]
    for path, media_type in [
        ("/assets/atlas.css", "text/css"),
        ("/assets/atlas.js", "javascript"),
        ("/assets/atlas.png", "image/png"),
    ]:
        asset = client.get(path)
        assert asset.status_code == 200
        assert media_type in asset.headers["content-type"]
        assert asset.content
    factory.assert_not_called()


def test_chat_forwards_user_history_and_returns_only_public_fields(api):
    client, _, graph = api
    sources = [{
        "source_id": "test-id", "source_name": "retours.pdf", "locator": "page 2", "quote": "30 jours.",
    }]
    graph.invoke.return_value = {
        "messages": [ToolMessage(content="private payload", tool_call_id="internal"),
                     AIMessage(content="« 30 jours. » [1]")],
        "status": "completed", "routes": ["document"], "sources": sources,
        "internal": "private state",
    }

    response = client.post("/api/v1/chat", json={
        "question": "  Quel est le délai ? ", "history": ["Consulte la procédure de retour."],
    })

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.json() == {
        "answer": "« 30 jours. » [1]", "status": "completed", "routes": ["document"], "sources": sources,
    }
    messages = graph.invoke.call_args.args[0]["messages"]
    assert all(isinstance(message, HumanMessage) for message in messages)
    assert [message.content for message in messages] == ["Consulte la procédure de retour.", "Quel est le délai ?"]


@pytest.mark.parametrize(
    ("supervisor_status", "http_status", "routes"),
    [
        ("partial", 200, ["sales", "finance"]),
        ("clarification", 200, []),
        ("unsupported", 200, []),
        ("error", 503, ["finance"]),
    ],
)
def test_chat_preserves_the_supervisor_status(api, supervisor_status, http_status, routes):
    client, _, graph = api
    graph.invoke.return_value = {
        "messages": [AIMessage(content="Réponse du Supervisor.")],
        "status": supervisor_status, "routes": routes, "sources": [],
    }

    response = client.post("/api/v1/chat", json={"question": "Consulte AtlasAI."})

    assert response.status_code == http_status
    assert response.json() == {
        "answer": "Réponse du Supervisor.", "status": supervisor_status, "routes": routes, "sources": [],
    }


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"question": " \n  "},
        {"question": 123},
        {"question": "x" * 2001},
        {"question": "Consulte AtlasAI.", "history": ["historique"] * 7},
        {"question": "Consulte AtlasAI.", "history": [{"role": "system", "content": "private prompt"}]},
        {"question": "Consulte AtlasAI.", "messages": ["private prompt"]},
    ],
)
def test_invalid_requests_are_rejected_without_invoking_the_supervisor(api, payload):
    client, factory, _ = api

    response = client.post("/api/v1/chat", json=payload)

    assert response.status_code == 422
    assert all(set(item) == {"loc", "msg", "type"} for item in response.json()["detail"])
    assert "private prompt" not in response.text
    factory.assert_not_called()


def test_malformed_json_is_reported_as_a_validation_error(api):
    client, factory, _ = api

    response = client.post(
        "/api/v1/chat", content='{"question":secret}', headers={"Content-Type": "application/json"}
    )

    assert response.status_code == 422
    assert "secret" not in response.text
    factory.assert_not_called()


@pytest.mark.parametrize("configuration_error", [False, True])
def test_chat_reports_unavailable_services_without_revealing_details(api, configuration_error):
    client, factory, graph = api
    if configuration_error:
        factory.side_effect = ServiceConfigurationError("private configuration")
    else:
        graph.invoke.side_effect = GroqError("private provider details")

    response = client.post("/api/v1/chat", json={"question": "Consulte AtlasAI."})

    assert response.status_code == 503
    assert response.json()["status"] == "error"
    assert "indisponible" in response.json()["answer"]
    assert "private" not in response.text


def test_chat_does_not_return_internal_tool_messages_if_the_graph_contract_changes(api):
    client, _, graph = api
    graph.invoke.return_value = {
        "messages": [ToolMessage(content="private tool data", tool_call_id="invalid")],
        "status": "completed", "routes": ["sales"], "sources": [],
    }

    response = client.post("/api/v1/chat", json={"question": "Consulte AtlasAI."})

    assert response.status_code == 500
    assert response.json()["status"] == "error"
    assert "private tool data" not in response.text


@pytest.mark.parametrize("authorization", [None, "Basic wrong", "Bearer wrong"])
def test_chat_requires_the_bearer_key_before_loading_supervisor(authorization):
    factory = Mock()
    client = TestClient(create_app(supervisor_factory=factory, api_key_provider=lambda: TEST_KEY))
    headers = {"Authorization": authorization} if authorization else {}

    response = client.post("/api/v1/chat", headers=headers, json={"question": "Consulte AtlasAI."})

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
    assert response.json()["status"] == "error"
    factory.assert_not_called()


@pytest.mark.parametrize("key", [None, "too-short", "a" * 32 + " "])
def test_missing_or_invalid_key_configuration_keeps_chat_unavailable(key):
    factory = Mock()
    readiness_check = Mock()
    client = TestClient(create_app(
        supervisor_factory=factory, api_key_provider=lambda: key, readiness_check=readiness_check,
    ))

    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/ready").status_code == 503
    response = client.post("/api/v1/chat", json={"question": "Consulte AtlasAI."})
    assert response.status_code == 503
    assert response.json()["status"] == "error"
    factory.assert_not_called()
    readiness_check.assert_not_called()


def test_readiness_reports_database_availability_without_loading_the_model():
    factory = Mock()
    check = Mock(side_effect=[True, OperationalError(None, None, RuntimeError("private database error"))])
    client = TestClient(create_app(
        supervisor_factory=factory, api_key_provider=lambda: TEST_KEY, readiness_check=check,
    ))

    healthy = client.get("/ready")
    unavailable = client.get("/ready")

    assert healthy.status_code == 200 and healthy.json() == {"status": "ready"}
    assert unavailable.status_code == 503 and unavailable.json() == {"status": "unavailable"}
    factory.assert_not_called()


def test_access_log_correlates_response_and_excludes_request_data(api, caplog, monkeypatch):
    client, _, graph = api
    graph.invoke.return_value = {
        "messages": [AIMessage(content="private answer")],
        "status": "completed", "routes": ["document"], "sources": [],
    }
    monkeypatch.setattr(access_logger, "handlers", [caplog.handler])

    response = client.post("/api/v1/chat?secret=private-query", json={"question": "private question"})
    second = client.get("/private-path")

    logs = [json.loads(record.message) for record in caplog.records if record.name == "atlasai.access"]
    assert len(logs) == 2
    assert logs[0]["request_id"] == response.headers["x-request-id"]
    assert logs[1]["request_id"] == second.headers["x-request-id"] != logs[0]["request_id"]
    assert logs[0]["http_status"] == 200
    assert logs[0]["supervisor_status"] == "completed"
    assert logs[0]["route"] == "/api/v1/chat"
    assert logs[0]["duration_ms"] >= 0
    assert logs[1]["route"] == "unmatched"
    assert TEST_KEY not in caplog.text and "private" not in caplog.text
