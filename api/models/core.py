"""PROMPT 0 tables (migration 0001): oauth_tokens, sources, items, push_subscriptions, settings."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, DateTime, Integer, String, Text, UniqueConstraint, Uuid
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from api.models.base import Base, EncryptedJSON, EncryptedText, TimestampMixin, new_uuid, utcnow

SOURCE_TYPES = ("gmail", "drive", "calendar", "keep", "nexus", "granola", "laptop")
# "app" = created inside this app (tasks, drafts, briefs); "fixture" = development fixtures only.
ITEM_SOURCE_TYPES = (*SOURCE_TYPES, "app", "fixture")
ITEM_KINDS = ("deadline", "event", "file", "answer", "task", "note", "draft", "brief")


class OAuthToken(Base):
    __tablename__ = "oauth_tokens"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    provider: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)  # "google"
    refresh_token: Mapped[str] = mapped_column(EncryptedText, nullable=False)
    access_token: Mapped[str | None] = mapped_column(EncryptedText)
    scopes: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    expiry: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    account_email: Mapped[str | None] = mapped_column(String(320))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class Source(Base):
    """One row per external source: feature flag + health. Columns after last_error_at: migration 0002."""

    __tablename__ = "sources"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    type: Mapped[str] = mapped_column(String(16), unique=True, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)  # short, content-free message
    last_error_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # 0002
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    consecutive_failures: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    cursor: Mapped[dict[str, Any] | None] = mapped_column(JSONB)  # sync cursor (no content)
    stats: Mapped[dict[str, Any] | None] = mapped_column(JSONB)  # counts only
    unreadable: Mapped[list[dict[str, Any]] | None] = mapped_column(EncryptedJSON)  # [{name, reason, at}]
    status_note: Mapped[str | None] = mapped_column(Text)  # e.g. "Not available on this account"


class Item(TimestampMixin, Base):
    """Anything on the surface: deadline, event, file, answer, task, note, draft, brief."""

    __tablename__ = "items"
    __table_args__ = (UniqueConstraint("source_type", "source_id", name="uq_items_source"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_uuid)
    kind: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    source_type: Mapped[str] = mapped_column(String(16), nullable=False)
    source_id: Mapped[str] = mapped_column(String(512), nullable=False)
    title: Mapped[str] = mapped_column(EncryptedText, nullable=False)
    meta: Mapped[str | None] = mapped_column(String(64))  # the one small meta value, if not derived from due_at
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    payload: Mapped[dict[str, Any] | None] = mapped_column(EncryptedJSON)  # what the description shows
    dismissed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    # 0003: deadline bookkeeping
    changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # due date moved
    removed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # removed at source
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # tasks


class PushSubscription(Base):
    __tablename__ = "push_subscriptions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    endpoint: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    keys: Mapped[dict[str, Any]] = mapped_column(EncryptedJSON, nullable=False)  # p256dh + auth
    device_label: Mapped[str | None] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Setting(Base):
    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(String(120), primary_key=True)
    value: Mapped[Any] = mapped_column(JSONB, nullable=True)  # operational values only, no personal content
