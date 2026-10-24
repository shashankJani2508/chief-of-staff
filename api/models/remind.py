"""PROMPT 3 tables (migration 0003): item_events, reminders, briefs, notifications."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import BigInteger, Date, DateTime, ForeignKey, String, Text, UniqueConstraint, Uuid
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from api.models.base import Base, EncryptedJSON, EncryptedText, utcnow


class ItemEvent(Base):
    """Change history shown in an item's description (first seen, moved, removed on Nexus, ...)."""

    __tablename__ = "item_events"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    item_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("items.id", ondelete="CASCADE"), nullable=False, index=True
    )
    event_type: Mapped[str] = mapped_column(String(32), nullable=False)  # first_seen|moved|removed|restored|...
    detail: Mapped[dict[str, Any] | None] = mapped_column(EncryptedJSON)  # {from, to, ...}
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Reminder(Base):
    __tablename__ = "reminders"
    __table_args__ = (UniqueConstraint("item_id", "fire_at", name="uq_reminders_item_fire"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    item_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("items.id", ondelete="CASCADE"), nullable=False, index=True
    )
    kind: Mapped[str] = mapped_column(String(16), nullable=False, default="t_minus_60")  # t_minus_60|at_time
    fire_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")  # pending|sent|cancelled
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Brief(Base):
    __tablename__ = "briefs"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    brief_date: Mapped[date] = mapped_column(Date, unique=True, nullable=False)  # IST calendar date
    is_monday: Mapped[bool] = mapped_column(default=False, nullable=False)
    content: Mapped[dict[str, Any]] = mapped_column(EncryptedJSON, nullable=False)  # sections + summary line
    item_ids: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    week_ahead_ids: Mapped[dict[str, str]] = mapped_column(JSONB, nullable=False, default=dict)  # id -> due_at iso
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Notification(Base):
    """Outbox for every push. dedupe_key is unique, so the same push can never be sent twice."""

    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    dedupe_key: Mapped[str] = mapped_column(String(200), unique=True, nullable=False)
    title: Mapped[str] = mapped_column(EncryptedText, nullable=False)
    body: Mapped[str | None] = mapped_column(EncryptedText)
    url: Mapped[str | None] = mapped_column(Text)  # in-app deep link, e.g. /today?open=<item id>
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error: Mapped[str | None] = mapped_column(Text)
