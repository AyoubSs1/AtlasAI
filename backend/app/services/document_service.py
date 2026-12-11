import hashlib
import math
import os
from pathlib import Path
from typing import TypedDict

from langchain_core.embeddings import Embeddings

from app.contracts import MAX_QUESTION_CHARACTERS
from app.database.session import SessionLocal
from app.repositories.document_repository import DocumentMatch, DocumentRepository, IndexedChunk
from app.services.document_embeddings import EmbeddingError, OllamaEmbeddings
from app.services.document_text import extract_chunks

SEARCH_LIMIT = 5
MIN_SIMILARITY = 0.30


class DocumentIngestion(TypedDict):
    source_id: str
    source_name: str
    chunk_count: int


class DocumentQueryError(ValueError):
    pass


def _normalize(vector: list[float]) -> list[float]:
    magnitude = math.hypot(*vector)
    if not math.isfinite(magnitude) or not magnitude:
        raise EmbeddingError("Le modèle d’embeddings a retourné un vecteur invalide.")
    return [value / magnitude for value in vector]


class DocumentService:
    def __init__(self, repository: DocumentRepository, embeddings: Embeddings, profile: str):
        self.repository = repository
        self.embeddings = embeddings
        self.profile = profile

    def ingest(self, path: str | Path) -> DocumentIngestion:
        source = Path(path)
        chunks = extract_chunks(source)
        vectors = self.embeddings.embed_documents([chunk.content for chunk in chunks])
        if len(vectors) != len(chunks) or len({len(vector) for vector in vectors}) != 1:
            raise EmbeddingError("Le modèle d’embeddings a retourné des vecteurs incompatibles.")

        indexed = [
            IndexedChunk(locator=chunk.locator, content=chunk.content, embedding=_normalize(vector))
            for chunk, vector in zip(chunks, vectors, strict=True)
        ]
        source_id = hashlib.sha256(os.fsencode(source.resolve())).hexdigest()
        source_name = " ".join(source.name.split())
        self.repository.replace_document(source_id, source_name, self.profile, indexed)
        return DocumentIngestion(source_id=source_id, source_name=source_name, chunk_count=len(indexed))

    def search(self, question: str) -> list[DocumentMatch]:
        question = question.strip()
        if not question:
            return []
        if len(question) > MAX_QUESTION_CHARACTERS:
            raise DocumentQueryError(
                f"La question doit contenir au plus {MAX_QUESTION_CHARACTERS} caractères."
            )

        embedding = _normalize(self.embeddings.embed_query(question))
        matches = self.repository.find_similar(embedding, self.profile, SEARCH_LIMIT)
        return [match for match in matches if match["similarity"] >= MIN_SIMILARITY]


def build_document_service() -> DocumentService:
    embeddings = OllamaEmbeddings(
        model=os.getenv("OLLAMA_EMBEDDING_MODEL", "embeddinggemma"),
        base_url=os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434"),
    )
    return DocumentService(DocumentRepository(SessionLocal), embeddings, embeddings.profile)
