from sqlalchemy import ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import ARRAY, DOUBLE_PRECISION
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class DocumentSource(Base):
    __tablename__ = "document_sources"

    source_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    source_name: Mapped[str] = mapped_column(Text)
    embedding_profile: Mapped[str] = mapped_column(Text, index=True)


class DocumentChunk(Base):
    __tablename__ = "document_chunks"

    source_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("document_sources.source_id", ondelete="CASCADE"), primary_key=True
    )
    position: Mapped[int] = mapped_column(primary_key=True)
    locator: Mapped[str] = mapped_column(Text)
    content: Mapped[str] = mapped_column(Text)
    embedding: Mapped[list[float]] = mapped_column(ARRAY(DOUBLE_PRECISION))
