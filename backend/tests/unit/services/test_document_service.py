from pathlib import Path
from unittest.mock import Mock, patch

import pytest
from langchain_core.embeddings import Embeddings

from app.repositories.document_repository import DocumentRepository
from app.services.document_embeddings import EmbeddingError
from app.services.document_service import DocumentService
from app.services.document_text import DocumentExtractionError, TextChunk, extract_chunks


def test_pdf_extraction_preserves_page_numbers_for_blank_pages(tmp_path):
    path = tmp_path / "guide.pdf"
    path.touch()
    with patch("app.services.document_text.subprocess.run") as extract:
        extract.return_value.stdout = "Page de garde\f\fRetours sous 30 jours.\f"
        chunks = extract_chunks(path)

    assert chunks == [TextChunk("page 1", "Page de garde"), TextChunk("page 3", "Retours sous 30 jours.")]
    assert extract.call_args.args[0][0] == "pdftotext"


def test_text_chunks_keep_line_ranges_and_overlap(tmp_path):
    path = tmp_path / "guide.md"
    path.write_text("\n".join(f"Ligne {number:03d} — informations relatives aux retours." for number in range(1, 38)))

    chunks = extract_chunks(path)

    assert len(chunks) > 1
    assert chunks[0].locator.startswith("lignes 1–")
    assert chunks[-1].locator.endswith("–37")
    assert all(0 < len(chunk.content) <= 1000 for chunk in chunks)
    assert any(line in chunks[1].content for line in chunks[0].content.splitlines()[-2:])


@pytest.mark.parametrize("filename", ["empty.txt", "other.csv"])
def test_invalid_document_cannot_replace_an_index(tmp_path, filename):
    path = tmp_path / filename
    path.touch()
    embeddings = Mock(spec=Embeddings)
    repository = Mock(spec=DocumentRepository)

    with pytest.raises(DocumentExtractionError):
        DocumentService(repository, embeddings, "test").ingest(path)

    embeddings.embed_documents.assert_not_called()
    repository.replace_document.assert_not_called()


def test_ingestion_normalizes_vectors_and_uses_stable_source_id(tmp_path):
    path = tmp_path / "retours.txt"
    path.write_text("Retours sous 30 jours.", encoding="utf-8")
    embeddings = Mock(spec=Embeddings)
    embeddings.embed_documents.return_value = [[3.0, 4.0]]
    repository = Mock(spec=DocumentRepository)
    service = DocumentService(repository, embeddings, "test")

    first = service.ingest(path)
    second = service.ingest(Path(str(path)))

    assert first == second
    assert first["chunk_count"] == 1
    repository.replace_document.assert_called_with(first["source_id"], "retours.txt", "test", [
        {"locator": "ligne 1", "content": "Retours sous 30 jours.", "embedding": [0.6, 0.8]},
    ])


@pytest.mark.parametrize("vectors", [[], [[0.0, 0.0]], [[float("nan"), 1.0]]])
def test_invalid_embeddings_fail_before_writing(tmp_path, vectors):
    path = tmp_path / "guide.txt"
    path.write_text("Délai de retour de 30 jours.", encoding="utf-8")
    repository = Mock(spec=DocumentRepository)
    embeddings = Mock(spec=Embeddings)
    embeddings.embed_documents.return_value = vectors

    with pytest.raises(EmbeddingError):
        DocumentService(repository, embeddings, "test").ingest(path)

    repository.replace_document.assert_not_called()


def test_retrieval_filters_low_similarity_and_bounds_the_query():
    repository = Mock(spec=DocumentRepository)
    repository.find_similar.return_value = [{"similarity": 0.60}, {"similarity": 0.20}]
    embeddings = Mock(spec=Embeddings)
    embeddings.embed_query.return_value = [1.0, 0.0]

    result = DocumentService(repository, embeddings, "test").search("  Quels sont les délais ? ")

    embeddings.embed_query.assert_called_once_with("Quels sont les délais ?")
    repository.find_similar.assert_called_once_with([1.0, 0.0], "test", 5)
    assert result == [{"similarity": 0.60}]
