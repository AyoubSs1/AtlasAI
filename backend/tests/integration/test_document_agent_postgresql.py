from unittest.mock import Mock
from uuid import uuid4

import pytest
from langchain_core.embeddings import Embeddings
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateSchema

from app.agents.document_agent import ExcerptChoice, ExcerptSelection, build_document_agent
from app.database.base import Base
from app.database.connection import engine
from app.database.models.document import DocumentChunk, DocumentSource
from app.repositories.document_repository import DocumentRepository
from app.services.document_embeddings import EmbeddingError
from app.services.document_service import DocumentService


@pytest.fixture
def repository():
    schema = f"document_test_{uuid4().hex}"
    with engine.connect() as connection, connection.begin() as transaction:
        connection.execute(CreateSchema(schema))
        connection.exec_driver_sql(f'SET LOCAL search_path TO "{schema}"')
        Base.metadata.create_all(connection, tables=[DocumentSource.__table__, DocumentChunk.__table__])
        yield DocumentRepository(lambda: Session(bind=connection, join_transaction_mode="create_savepoint"))
        transaction.rollback()


def test_document_rag_retrieves_persisted_passages_with_a_source(repository, tmp_path):
    policy = tmp_path / "retours.md"
    policy.write_text("# Retours\nLes retours sont acceptés pendant 30 jours.", encoding="utf-8")
    support = tmp_path / "support.txt"
    support.write_text("Le support est joignable le lundi.", encoding="utf-8")
    embeddings = Mock(spec=Embeddings)
    embeddings.embed_documents.side_effect = [[[4.0, 0.0]], [[0.0, 3.0]]]
    embeddings.embed_query.return_value = [2.0, 0.0]
    service = DocumentService(repository, embeddings, "test-v1")

    policy_id = service.ingest(policy)["source_id"]
    service.ingest(support)

    model = Mock(spec=BaseChatModel)
    model.with_structured_output.return_value.invoke.return_value = ExcerptSelection(excerpts=[
        ExcerptChoice(passage_id=1, quote="Les retours sont acceptés pendant 30 jours."),
    ])
    reader = DocumentService(repository, embeddings, "test-v1")
    result = build_document_agent(reader, model).invoke({
        "messages": [HumanMessage(content="Quel est le délai de retour ?")]
    })

    assert len(result["sources"]) == 1
    assert result["sources"][0]["source_id"] == policy_id
    assert "retours.md, lignes 1–2" in result["messages"][-1].content
    assert not DocumentService(repository, embeddings, "test-v2").search("délai")


def test_reindexing_replaces_chunks_and_failed_reindex_keeps_existing_copy(repository, tmp_path):
    path = tmp_path / "procedures.txt"
    path.write_text("Retours sous 15 jours.", encoding="utf-8")
    embeddings = Mock(spec=Embeddings)
    embeddings.embed_documents.return_value = [[1.0, 0.0]]
    embeddings.embed_query.return_value = [1.0, 0.0]
    service = DocumentService(repository, embeddings, "test-v1")
    first = service.ingest(path)

    path.write_text("Retours sous 30 jours.", encoding="utf-8")
    assert service.ingest(path)["source_id"] == first["source_id"]

    path.write_text("Retours sous 60 jours.", encoding="utf-8")
    embeddings.embed_documents.side_effect = EmbeddingError("service indisponible")
    with pytest.raises(EmbeddingError):
        service.ingest(path)

    matches = service.search("Retours")
    assert len(matches) == 1
    assert matches[0]["content"] == "Retours sous 30 jours."
