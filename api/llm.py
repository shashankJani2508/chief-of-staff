"""The single LLM interface (CLAUDE.md: "one module behind a single interface").

Every feature calls `get_llm().generate_json(...)` with a Pydantic schema. The provider is swappable
(LLM_PROVIDER=gemini|fake). Verified against the installed google-genai 2.33.0 and a live call:
`client.models.generate_content(model, contents, config=GenerateContentConfig(system_instruction,
temperature, response_mime_type="application/json", response_json_schema, thinking_config))`.

Privacy gate: pass `personal=True` whenever the prompt contains text from Shashank's real sources
(Gmail, Drive, laptop, Granola, Keep, Nexus). Unless GEMINI_DATA_POLICY=all (paid-tier key only), such
calls raise PersonalDataBlocked and NOTHING is sent. Command-box text and fixture documents use
personal=False.
"""

from __future__ import annotations

import logging
import time
from collections import deque
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from functools import lru_cache
from typing import Any, Literal, Protocol, TypeVar

from pydantic import BaseModel, ValidationError

from api.config import get_settings

log = logging.getLogger("cos.llm")

T = TypeVar("T", bound=BaseModel)
Tier = Literal["fast", "smart"]


class LLMError(RuntimeError):
    """Provider failed after bounded retries, or returned output that failed validation twice."""


class LLMUnavailable(LLMError):
    """No provider configured (e.g. no API key)."""


class PersonalDataBlocked(LLMError):
    """The data policy forbids sending real personal text to the LLM provider."""


class LLM(Protocol):
    def generate_json(
        self,
        *,
        purpose: str,
        system: str,
        prompt: str,
        schema: type[T],
        personal: bool,
        tier: Tier = "fast",
        images: list[tuple[bytes, str]] | None = None,
    ) -> T: ...

    def generate_text(
        self, *, purpose: str, system: str, prompt: str, personal: bool, tier: Tier = "smart"
    ) -> str: ...


_upload_consent: ContextVar[bool] = ContextVar("llm_upload_consent", default=False)


@contextmanager
def upload_consent(given: bool) -> Iterator[None]:
    """Request-scoped: Shashank explicitly agreed to send THIS upload to the provider, even under
    GEMINI_DATA_POLICY=fixtures_only. Scheduler jobs never enter this context, so they stay blocked."""
    token = _upload_consent.set(bool(given))
    try:
        yield
    finally:
        _upload_consent.reset(token)


def check_policy(personal: bool) -> None:
    if personal and not get_settings().personal_data_to_llm_allowed and not _upload_consent.get():
        raise PersonalDataBlocked(
            "Personal text is not sent to the AI provider while GEMINI_DATA_POLICY=fixtures_only"
        )


class GeminiLLM:
    """Google Gemini Developer API via the official google-genai SDK."""

    MAX_ATTEMPTS = 3

    def __init__(self, api_keys: list[str], model_fast: str, model_smart: str, timeout_s: float):
        from google import genai
        from google.genai import types

        if not api_keys:
            raise LLMUnavailable("GEMINI_API_KEYS is empty")
        self._types = types
        http = types.HttpOptions(timeout=int(timeout_s * 1000))
        self._clients = [genai.Client(api_key=k, http_options=http) for k in api_keys]
        self._models = {"fast": model_fast, "smart": model_smart}

    def _call(self, tier: Tier, fn: Callable[[Any, str], Any], purpose: str) -> Any:
        from google.genai import errors

        model = self._models[tier]
        last: Exception | None = None
        for attempt in range(self.MAX_ATTEMPTS):
            for idx, client in enumerate(self._clients):
                try:
                    started = time.monotonic()
                    out = fn(client, model)
                    log.info("llm ok purpose=%s model=%s key=%d ms=%d", purpose, model, idx,
                             int((time.monotonic() - started) * 1000))
                    return out
                except errors.APIError as exc:
                    last = exc
                    code = getattr(exc, "code", None)
                    # 401/403: bad key -> try next key. 429/5xx: try next key, then back off.
                    log.warning("llm error purpose=%s model=%s key=%d code=%s", purpose, model, idx, code)
                    if code not in (401, 403, 429, 500, 502, 503, 504):
                        raise LLMError(f"LLM request rejected (HTTP {code})") from exc
                except Exception as exc:  # network / timeout
                    last = exc
                    log.warning("llm transport error purpose=%s key=%d type=%s", purpose, idx,
                                type(exc).__name__)
            time.sleep(min(2**attempt, 8))
        raise LLMError(f"LLM unavailable after {self.MAX_ATTEMPTS} attempts") from last

    def generate_json(
        self, *, purpose: str, system: str, prompt: str, schema: type[T], personal: bool,
        tier: Tier = "fast", images: list[tuple[bytes, str]] | None = None,
    ) -> T:
        check_policy(personal)
        types = self._types
        contents: Any = prompt
        if images:
            contents = [*(types.Part.from_bytes(data=d, mime_type=m) for d, m in images), prompt]
        config = types.GenerateContentConfig(
            system_instruction=system,
            temperature=0,
            response_mime_type="application/json",
            response_json_schema=schema.model_json_schema(),
            thinking_config=types.ThinkingConfig(thinking_level="MINIMAL" if tier == "fast" else "LOW"),
        )
        for validation_try in range(2):  # validate; retry once on invalid output
            resp = self._call(
                tier, lambda c, m: c.models.generate_content(model=m, contents=contents, config=config), purpose
            )
            raw = resp.text or ""
            try:
                return schema.model_validate_json(raw)
            except ValidationError:
                log.warning("llm invalid json purpose=%s try=%d", purpose, validation_try)
        raise LLMError("LLM output failed schema validation twice")

    def generate_text(
        self, *, purpose: str, system: str, prompt: str, personal: bool, tier: Tier = "smart"
    ) -> str:
        check_policy(personal)
        types = self._types
        config = types.GenerateContentConfig(
            system_instruction=system,
            temperature=0.2,
            thinking_config=types.ThinkingConfig(thinking_level="LOW"),
        )
        resp = self._call(
            tier, lambda c, m: c.models.generate_content(model=m, contents=prompt, config=config), purpose
        )
        return (resp.text or "").strip()


class FakeLLM:
    """Deterministic stand-in for tests and offline development.

    Queue responses with `push(...)` (a BaseModel instance, a dict, a JSON string, or an Exception).
    `calls` records every request so tests can assert what was (and was not) sent.
    """

    def __init__(self) -> None:
        self.queue: deque[Any] = deque()
        self.calls: list[dict[str, Any]] = []
        self.default: Callable[[str, str, type[BaseModel] | None], Any] | None = None

    def push(self, *responses: Any) -> FakeLLM:
        self.queue.extend(responses)
        return self

    def _next(self, purpose: str, prompt: str, schema: type[BaseModel] | None) -> Any:
        if self.queue:
            nxt = self.queue.popleft()
        elif self.default is not None:
            nxt = self.default(purpose, prompt, schema)
        else:
            raise LLMUnavailable("FakeLLM has no queued response")
        if isinstance(nxt, Exception):
            raise nxt
        return nxt

    def generate_json(
        self, *, purpose: str, system: str, prompt: str, schema: type[T], personal: bool,
        tier: Tier = "fast", images: list[tuple[bytes, str]] | None = None,
    ) -> T:
        check_policy(personal)
        self.calls.append({"purpose": purpose, "system": system, "prompt": prompt, "tier": tier,
                           "personal": personal, "images": len(images or [])})  # a count, never the bytes
        for _ in range(2):
            nxt = self._next(purpose, prompt, schema)
            try:
                if isinstance(nxt, schema):
                    return nxt
                if isinstance(nxt, str):
                    return schema.model_validate_json(nxt)
                return schema.model_validate(nxt)
            except ValidationError:
                continue
        raise LLMError("LLM output failed schema validation twice")

    def generate_text(
        self, *, purpose: str, system: str, prompt: str, personal: bool, tier: Tier = "smart"
    ) -> str:
        check_policy(personal)
        self.calls.append({"purpose": purpose, "system": system, "prompt": prompt, "tier": tier,
                           "personal": personal})
        return str(self._next(purpose, prompt, None))


_override: LLM | None = None


def set_llm(llm: LLM | None) -> None:
    """Tests: install a FakeLLM (or reset with None)."""
    global _override
    _override = llm
    _build.cache_clear()


@lru_cache
def _build() -> LLM:
    s = get_settings()
    if s.llm_provider == "gemini":
        return GeminiLLM(s.gemini_keys, s.llm_model_fast, s.llm_model_smart, s.llm_timeout_s)
    return FakeLLM()


def get_llm() -> LLM:
    return _override if _override is not None else _build()
