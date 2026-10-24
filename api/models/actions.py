"""PROMPT 5 tables (migration 0005): drafts, calendar_proposals, tools."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, Integer, String, Text, Uuid
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from api.models.base import Base, EncryptedText, TimestampMixin, new_uuid, utcnow


class Draft(TimestampMixin, Base):
    """Email drafts live only inside this app. They are never sent or pushed to Gmail."""

    __tablename__ = "drafts"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_uuid)
    thread_document_id: Mapped[int | None] = mapped_column(Integer)  # documents.id of the email, if known
    to_addr: Mapped[str | None] = mapped_column(EncryptedText)
    subject: Mapped[str] = mapped_column(EncryptedText, nullable=False)
    body: Mapped[str] = mapped_column(EncryptedText, nullable=False)
    instruction: Mapped[str | None] = mapped_column(EncryptedText)
    dismissed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class CalendarProposal(Base):
    """A proposed calendar block. Written to Google Calendar only after a one-time Confirm."""

    __tablename__ = "calendar_proposals"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_uuid)
    title: Mapped[str] = mapped_column(EncryptedText, nullable=False)
    start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    end_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    calendar_id: Mapped[str] = mapped_column(String(200), nullable=False, default="primary")
    confirm_token_hash: Mapped[str] = mapped_column(String(64), nullable=False)  # sha256 of one-time token
    token_expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="proposed")
    # proposed | confirmed | cancelled | undone | failed
    created_event_id: Mapped[str | None] = mapped_column(String(256))  # the ONLY event Undo may delete
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    undo_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Tool(Base):
    __tablename__ = "tools"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    aliases: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    description: Mapped[str | None] = mapped_column(Text)
    url: Mapped[str] = mapped_column(Text, nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
