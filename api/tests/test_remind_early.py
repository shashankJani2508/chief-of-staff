"""Reminders sent early within a slow timer's window (REMINDER_EARLY_MIN, used on the free serverless plan)."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import timedelta

import pytest
from sqlalchemy.orm import Session

from api.config import get_settings
from api.remind.reminders import check_reminders
from api.tests.test_remind_core import NOW, _deadline


@pytest.fixture
def early_14(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("REMINDER_EARLY_MIN", "14")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_default_does_not_send_early(db: Session) -> None:
    due = NOW + timedelta(hours=3)
    _deadline(db, "Case 4 submission", due)
    assert check_reminders(db, now=due - timedelta(minutes=70))["sent"] == 0


def test_early_window_sends_before_fire_time_but_not_sooner(db: Session, early_14: None) -> None:
    due = NOW + timedelta(hours=3)
    _deadline(db, "Case 4 submission", due)
    assert check_reminders(db, now=due - timedelta(minutes=80))["sent"] == 0  # 20 min before fire_at
    assert check_reminders(db, now=due - timedelta(minutes=70))["sent"] == 1  # 10 min before fire_at
    assert check_reminders(db, now=due - timedelta(minutes=60))["sent"] == 0  # never twice
