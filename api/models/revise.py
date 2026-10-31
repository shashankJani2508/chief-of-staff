"""PROMPT 4 tables (migration 0004): courses, pack_cache, pack_hidden."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from api.models.base import Base, EncryptedBytes, EncryptedJSON, EncryptedText, utcnow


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
    # Courses tab (migration 0006): filled from Nexus list_courses
    instructor: Mapped[str | None] = mapped_column(String(160))
    instructor_linkedin: Mapped[str | None] = mapped_column(Text)
    nexus_id: Mapped[str | None] = mapped_column(String(64), unique=True)
    kind: Mapped[str | None] = mapped_column(String(16), default="core", server_default="core")  # core|other
    starts_on: Mapped[date | None] = mapped_column(Date)
    ends_on: Mapped[date | None] = mapped_column(Date)


class CourseSession(Base):
    """One scheduled class of a course (Nexus get_schedule event)."""

    __tablename__ = "course_sessions"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    course_id: Mapped[int] = mapped_column(
        ForeignKey("courses.id", ondelete="CASCADE"), nullable=False, index=True
    )
    nexus_event_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    title: Mapped[str] = mapped_column(EncryptedText, nullable=False)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    room: Mapped[str | None] = mapped_column(String(160))
    meeting_link: Mapped[str | None] = mapped_column(Text)
    notes: Mapped[str | None] = mapped_column(EncryptedText)
    attachments: Mapped[list[dict[str, Any]] | None] = mapped_column(EncryptedJSON)
    attendance_required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False,
                                                      server_default="false")
    cancelled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="scheduled",
                                        server_default="scheduled")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), default=utcnow, onupdate=utcnow, nullable=False
    )


class NoteImage(Base):
    """The original photo of a handwritten note (encrypted). The transcription is a Document."""

    __tablename__ = "note_images"
    __table_args__ = (UniqueConstraint("document_id", name="uq_note_images_document"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), nullable=False)
    mime: Mapped[str] = mapped_column(String(32), nullable=False)
    width: Mapped[int | None] = mapped_column(Integer)
    height: Mapped[int | None] = mapped_column(Integer)
    data: Mapped[bytes] = mapped_column(EncryptedBytes, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), default=utcnow, nullable=False
    )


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
