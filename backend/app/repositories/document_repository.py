from collections.abc import Callable
from typing import TypedDict

from sqlalchemy import bindparam, delete, insert, text
from sqlalchemy.dialects.postgresql import ARRAY, DOUBLE_PRECISION
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.database.models.document import DocumentChunk, DocumentSource


class IndexedChunk(TypedDict):
    locator: str
    content: str
    embedding: list[float]


class DocumentMatch(TypedDict):
    source_id: str
    source_name: str
    locator: str
    content: str
    similarity: float


# Embeddings are unit vectors, so their dot product is their cosine similarity.
SIMILARITY_SEARCH = text("""
    SELECT source.source_id, source.source_name, chunk.locator, chunk.content,
           (SELECT sum(stored * query)
            FROM unnest(chunk.embedding, :embedding) AS vector(stored, query)) AS similarity
    FROM document_chunks AS chunk
    JOIN document_sources AS source USING (source_id)
    WHERE source.embedding_profile = :profile
      AND cardinality(chunk.embedding) = cardinality(:embedding)
    ORDER BY similarity DESC, source.source_id, chunk.position
    LIMIT :limit
""").bindparams(bindparam("embedding", type_=ARRAY(DOUBLE_PRECISION)))


class DocumentRepository:
    def __init__(self, session_factory: Callable[[], Session]):
        self.session_factory = session_factory

    def replace_document(
        self, source_id: str, name: str, profile: str, chunks: list[IndexedChunk]
    ) -> None:
        source = pg_insert(DocumentSource).values(
            source_id=source_id, source_name=name, embedding_profile=profile
        )
        # The upsert locks this source until its new chunks are committed.
        source = source.on_conflict_do_update(
            index_elements=[DocumentSource.source_id],
            set_={
                "source_name": source.excluded.source_name,
                "embedding_profile": source.excluded.embedding_profile,
            },
        )
        with self.session_factory() as session, session.begin():
            session.execute(source)
            session.execute(delete(DocumentChunk).where(DocumentChunk.source_id == source_id))
            session.execute(insert(DocumentChunk), [
                {"source_id": source_id, "position": position, **chunk}
                for position, chunk in enumerate(chunks)
            ])

    def find_similar(self, embedding: list[float], profile: str, limit: int) -> list[DocumentMatch]:
        with self.session_factory() as session:
            rows = session.execute(SIMILARITY_SEARCH, {
                "embedding": embedding, "profile": profile, "limit": limit,
            })
            return [
                DocumentMatch(
                    source_id=source_id, source_name=name, locator=locator,
                    content=content, similarity=similarity,
                )
                for source_id, name, locator, content, similarity in rows
            ]
