import json
from unittest.mock import Mock

import pytest
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage

from app.agents.document_agent import ExcerptChoice, ExcerptSelection, build_document_agent
from app.services.document_embeddings import EmbeddingError
from app.services.document_service import DocumentService


@pytest.fixture
def model():
    return Mock(spec=BaseChatModel)


@pytest.fixture
def service():
    service = Mock(spec=DocumentService)
    service.search.return_value = [{
        "source_id": "source-1", "source_name": "retours.pdf", "locator": "page 3",
        "content": "Le délai de retour est de 130 jours.\nContactez le support.", "similarity": 0.83,
    }]
    return service


def invoke_agent(service, model, question):
    return build_document_agent(service, model).invoke({"messages": [HumanMessage(content=question)]})


def test_agent_cites_only_verified_quotes_and_hides_retrieval_state(service, model):
    selector = model.with_structured_output.return_value
    selector.invoke.return_value = ExcerptSelection(excerpts=[
        ExcerptChoice(passage_id=1, quote="Le délai de retour est de 130 jours."),
        ExcerptChoice(passage_id=1, quote="30 jours."),
        ExcerptChoice(passage_id=50, quote="Contactez le support."),
    ])

    result = invoke_agent(service, model, "Quel est le délai de retour ?")

    service.search.assert_called_once_with("Quel est le délai de retour ?")
    payload = json.loads(selector.invoke.call_args.args[0][-1].content)
    assert payload == {
        "question": "Quel est le délai de retour ?",
        "passages": [{"id": 1, "text": service.search.return_value[0]["content"]}],
    }
    assert "matches" not in result
    assert result["sources"] == [{
        "source_id": "source-1", "source_name": "retours.pdf", "locator": "page 3",
        "quote": "Le délai de retour est de 130 jours.",
    }]
    assert "retours.pdf, page 3" in result["messages"][-1].content


def test_agent_reports_no_evidence_when_citations_are_invalid(service, model):
    model.with_structured_output.return_value.invoke.return_value = ExcerptSelection(excerpts=[
        ExcerptChoice(passage_id=1, quote="Le délai est de 21 jours."),
    ])

    result = invoke_agent(service, model, "Quel est le délai ?")

    assert result["sources"] == []
    assert "aucun passage" in result["messages"][-1].content


def test_agent_skips_generation_when_no_matches_are_available(service, model):
    service.search.return_value = []

    result = invoke_agent(service, model, "Où puis-je lire les tarifs ?")

    model.with_structured_output.return_value.invoke.assert_not_called()
    assert result["sources"] == []
    assert "aucun passage" in result["messages"][-1].content


def test_agent_handles_embedding_failure_without_exposing_details(service, model):
    service.search.side_effect = EmbeddingError("private HTTP details")

    result = invoke_agent(service, model, "Où puis-je lire les tarifs ?")

    model.with_structured_output.return_value.invoke.assert_not_called()
    assert result["sources"] == []
    assert "Réessayez plus tard" in result["messages"][-1].content
    assert "private HTTP" not in result["messages"][-1].content
