"""Router: schema validation, slash commands, retry-then-unclear, sanitising, and the command route."""

from __future__ import annotations

from typing import Any

import pytest
from pydantic import ValidationError

from api import handlers
from api.handlers import INTENTS, HandlerRequest
from api.llm import FakeLLM
from api.router import SLASH, RouterResult, classify, classify_with_mode
from api.routes.command import ERROR_TEXT, UNCLEAR_TEXT
from api.schemas import MessageResult


def rr(intent: str, **kw: Any) -> dict[str, Any]:
    return {"intent": intent, "reason": "test", **kw}


def test_router_result_validation() -> None:
    with pytest.raises(ValidationError):
        RouterResult.model_validate({"intent": "send_email"})
    with pytest.raises(ValidationError):
        RouterResult.model_validate({"intent": "find_file", "alternatives": ["nope"]})
    ok = RouterResult.model_validate(rr("find_file"))
    assert ok.ambiguous is False and ok.alternatives == [] and ok.entities.query is None


def test_alternatives_sanitised() -> None:
    alts = ["find_file", "whats_due", "whats_due", "unclear", "brief", "revise"]
    r = RouterResult.model_validate(rr("find_file", ambiguous=True, alternatives=alts))
    assert r.alternatives == ["whats_due", "brief"] and r.ambiguous
    r = RouterResult.model_validate(rr("find_file", ambiguous=False, alternatives=["whats_due"]))
    assert r.alternatives == []  # only when ambiguous
    r = RouterResult.model_validate(rr("find_file", ambiguous=True, alternatives=["find_file"]))
    assert r.ambiguous is False and r.alternatives == []  # nothing valid left -> not ambiguous
    r = RouterResult.model_validate(rr("unclear", ambiguous=True, alternatives=["brief"]))
    assert r.ambiguous is False and r.alternatives == []


def test_slash_commands_make_no_llm_calls(fake_llm: FakeLLM) -> None:
    for cmd, intent in SLASH.items():
        res, mode = classify_with_mode(f"{cmd} FSA tomorrow 9am")
        assert res.intent == intent and mode == "slash"
        assert res.entities.query == "FSA tomorrow 9am"
        assert res.entities.datetime_text == "tomorrow 9am"
    assert classify("/tool cricket optimizer").entities.tool_name == "cricket optimizer"
    assert fake_llm.calls == []


def test_llm_call_is_fast_and_not_personal(fake_llm: FakeLLM) -> None:
    fake_llm.push(rr("whats_due"))
    assert classify("FSA report due?").intent == "whats_due"
    call = fake_llm.calls[0]
    assert call["purpose"] == "router" and call["tier"] == "fast" and call["personal"] is False
    assert "FSA report due?" in call["prompt"]


def test_invalid_twice_then_unclear(fake_llm: FakeLLM) -> None:
    fake_llm.push("not json", {"intent": "bogus"})
    res, mode = classify_with_mode("FSA")
    assert res.intent == "unclear" and mode == "fallback"


def test_invalid_once_then_valid(fake_llm: FakeLLM) -> None:
    fake_llm.push("not json", rr("brief"))
    assert classify("what's my day").intent == "brief"


def test_datetime_text_must_be_verbatim(fake_llm: FakeLLM) -> None:
    fake_llm.push(rr("capture_task", entities={"datetime_text": "2026-10-25T09:00"}))
    assert classify("remind me to submit FSA tomorrow 9am").entities.datetime_text == "tomorrow 9am"
    fake_llm.push(rr("capture_task", entities={"datetime_text": "TOMORROW 9AM"}))
    assert classify("remind me tomorrow 9am").entities.datetime_text == "tomorrow 9am"
    fake_llm.push(rr("find_file", entities={"datetime_text": "next year"}))
    assert classify("my CV").entities.datetime_text is None


# ---------- POST /api/command ----------


def post(client: Any, text: str, **context: str) -> dict[str, Any]:
    resp = client.post("/api/command", json={"text": text, "context": context})
    assert resp.status_code == 200, resp.text
    return resp.json()  # type: ignore[no-any-return]


def test_command_requires_login(client: Any) -> None:
    assert client.post("/api/command", json={"text": "FSA"}).status_code == 401


def test_ambiguous_gives_two_chips(auth_client: Any, fake_llm: FakeLLM) -> None:
    fake_llm.push(rr("find_file", ambiguous=True, alternatives=["whats_due", "ask_docs"], entities={"query": "FSA"}))
    out = post(auth_client, "FSA")
    assert out["intent"] == "find_file" and out["result"]["type"] == "chips"
    chips = out["result"]["chips"]
    assert [c["command"] for c in chips] == ["/find FSA", "/due FSA"]
    assert [c["label"] for c in chips] == ["Find FSA files", "FSA deadlines"]
    assert out["debug"] is None  # APP_ENV=test: reason never leaves the server


def test_unclear_gives_line_and_three_chips(auth_client: Any, fake_llm: FakeLLM) -> None:
    fake_llm.push(rr("unclear"))
    out = post(auth_client, "hmm")
    assert out["result"]["text"] == UNCLEAR_TEXT
    assert [c["command"] for c in out["result"]["chips"]] == ["/find hmm", "/due hmm", "/schedule hmm"]


def test_llm_down_gives_unclear(auth_client: Any, fake_llm: FakeLLM) -> None:
    out = post(auth_client, "FSA")  # FakeLLM with an empty queue raises LLMUnavailable
    assert out["intent"] == "unclear" and out["result"]["text"] == UNCLEAR_TEXT


@pytest.mark.parametrize("intent", [i for i in INTENTS if i != "unclear"])
def test_every_intent_reaches_dispatch(auth_client: Any, fake_llm: FakeLLM, monkeypatch: pytest.MonkeyPatch,
                                       intent: str) -> None:
    monkeypatch.setattr(handlers, "HANDLERS", {})  # no feature handlers -> the PROMPT stub line
    fake_llm.push(rr(intent))
    out = post(auth_client, "something", tab="find")
    assert out["intent"] == intent
    assert out["result"] == {"type": "message", "text": f"{intent} comes in PROMPT {handlers.STUB_PROMPT[intent]}"}


def test_handler_receives_entities_and_context(auth_client: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[HandlerRequest] = []

    def fake(req: HandlerRequest) -> MessageResult:
        seen.append(req)
        return MessageResult(text="ok")

    monkeypatch.setattr(handlers, "HANDLERS", {"revise": fake})
    out = post(auth_client, "/revise marketing", tab="revise", pack_key="course:3")
    assert out["result"]["text"] == "ok"
    assert seen[0].entities["course"] == "marketing" and seen[0].context == {"tab": "revise", "pack_key": "course:3"}


def test_handler_exception_gives_friendly_line(auth_client: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(req: HandlerRequest) -> MessageResult:
        raise RuntimeError("secret text must not leak")

    monkeypatch.setattr(handlers, "HANDLERS", {"find_file": boom})
    out = post(auth_client, "/find CV")
    assert out["result"] == {"type": "message", "text": ERROR_TEXT}
