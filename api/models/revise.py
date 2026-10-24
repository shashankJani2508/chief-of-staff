"""PROMPT 4 tables (migration 0004): courses, pack_cache, pack_hidden."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from api.models.base import Base, EncryptedJSON, utcnow


class Course(Base):
    __tablename__ = "courses"
    __table_args__ = (UniqueConstraint("term", "name", name="uq_courses_term_name"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    term: Mapped[str] = mapped_column(String(32), nullable=False)  # e.g. "Term 1"
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    aliases: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)  # ["FSA", ...]
    source: Mapped[str] = mapped_column(String(16), nullable=False, default="tags")  # nexus|tags|manual
    merged_into_id: Mapped[int | None] = mapped_column(ForeignKey("courses.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class PackCache(Base):
    """Pre-built packs. pack_key = "course:<id>" or "interview:<sha of company|role>"."""

    __tablename__ = "pack_cache"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    pack_key: Mapped[str] = mapped_column(String(200), unique=True, nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)  # revise|interview
    content: Mapped[dict[str, Any]] = mapped_column(EncryptedJSON, nullable=False)
    docs_hash: Mapped[str] = mapped_column(String(64), nullable=False)  # rebuild when the pack's docs change
    built_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    build_ms: Mapped[int | None] = mapped_column(Integer)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PackHidden(Base):
    """A document deleted from one pack only (Undo-able)."""

    __tablename__ = "pack_hidden"
    __table_args__ = (UniqueConstraint("pack_key", "document_id", name="uq_pack_hidden"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    pack_key: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    document_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
