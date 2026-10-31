"""PROMPT 2 tables (migration 0002): documents, passages, device_tokens, recent_searches."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column, relationship

from api.models.base import Base, EncryptedJSON, EncryptedText, TimestampMixin, utcnow

EMBEDDING_DIM = 768  # gemini-embedding-2 at output_dimensionality=768; keep in sync with settings.embedding_dim

DOC_TYPES = (
    "cv",
    "pre_read",
    "case_brief",
    "session_notes",
    "slides",
    "assignment",
    "submission",
    "data_sheet",
    "email",
    "meeting_notes",
    "personal_note",
    "interview_notes",
    "other",
)


class Document(TimestampMixin, Base):
    __tablename__ = "documents"
    __table_args__ = (UniqueConstraint("source_type", "source_id", name="uq_documents_source"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    source_type: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    source_id: Mapped[str] = mapped_column(String(512), nullable=False)
    title: Mapped[str] = mapped_column(EncryptedText, nullable=False)
    path: Mapped[str | None] = mapped_column(EncryptedText)  # "Google Drive › Placements › CV.pdf" or laptop path
    link: Mapped[str | None] = mapped_column(Text)  # webViewLink / Gmail thread link; None for laptop files
    mime: Mapped[str | None] = mapped_column(String(160))
    modified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    content_hash: Mapped[str | None] = mapped_column(String(64))
    ai_description: Mapped[str | None] = mapped_column(EncryptedText)
    described_hash: Mapped[str | None] = mapped_column(String(64))  # content_hash the description was made from
    doc_type: Mapped[str | None] = mapped_column(String(32), index=True)
    course: Mapped[str | None] = mapped_column(String(160), index=True)
    term: Mapped[str | None] = mapped_column(String(32), index=True)
    project: Mapped[str | None] = mapped_column(String(160))
    tags_locked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)  # Shashank's fix wins
    extra: Mapped[dict[str, Any] | None] = mapped_column(EncryptedJSON)  # email from/to/date, etc.
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # removed at the source
    dismissed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)

    passages: Mapped[list[Passage]] = relationship(
        back_populates="document", cascade="all, delete-orphan", order_by="Passage.position"
    )


class Passage(Base):
    __tablename__ = "passages"
    __table_args__ = (
        Index(
            "ix_passages_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_with={"m": 16, "ef_construction": 64},
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
        Index("ix_passages_tsv", "tsv", postgresql_using="gin"),
        Index("ix_passages_ntokens", "ntokens"),
        Index("ix_passages_tsv_null", "id", postgresql_where=text("tsv IS NULL")),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    document_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    location: Mapped[str] = mapped_column(EncryptedText, nullable=False)  # `p. 7`, `Slide 12`, ...
    text: Mapped[str] = mapped_column(EncryptedText, nullable=False)
    embedding: Mapped[list[float] | None] = mapped_column(Vector(EMBEDDING_DIM))  # null until embedded
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    # Blind keyword index (api/find/blind.py): keyed-hash lexemes, never words. NULL until indexed.
    tsv: Mapped[Any | None] = mapped_column(TSVECTOR, deferred=True)
    ntokens: Mapped[int | None] = mapped_column(Integer)

    document: Mapped[Document] = relationship(back_populates="passages")

    @property
    def ref(self) -> str:
        """The passage id shown to the LLM and used in citations."""
        return f"p_{self.id}"


class DeviceToken(Base):
    """Revocable token for the laptop helper. Only a SHA-256 hash of the token is stored."""

    __tablename__ = "device_tokens"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    label: Mapped[str] = mapped_column(String(120), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class RecentSearch(Base):
    __tablename__ = "recent_searches"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    text: Mapped[str] = mapped_column(EncryptedText, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False, index=True
    )
