"""Embedding interface (EMBEDDINGS_PROVIDER=gemini|local).

gemini: `gemini-embedding-2` at output_dimensionality=768 (verified with a live call). Per Google's
embeddings docs, gemini-embedding-2 takes no task_type; the task goes in the text instead:
  query:    "task: search result | query: {text}"
  document: "title: {title} | text: {text}"   (title "none" when unknown)
and non-default dimensions are renormalised automatically.

local: deterministic feature-hashing vectors (no network). Used by tests and when no key is set.
It only captures word overlap, so semantic search quality is far lower than gemini.

Privacy gate: `personal=True` texts are refused (PersonalDataBlocked) under GEMINI_DATA_POLICY=fixtures_only
when the provider is gemini. Callers then store the passage with embedding=NULL (BM25-only) and a
backfill job embeds it later if the policy changes.
"""

from __future__ import annotations

import hashlib
import logging
import math
import re
import time
from functools import lru_cache
from typing import Any, Protocol

from api.config import get_settings
from api.llm import LLMError, LLMUnavailable, check_policy

log = logging.getLogger("cos.embeddings")

_TOKEN = re.compile(r"[a-z0-9]+")


class Embedder(Protocol):
    dim: int
    name: str  # stored nowhere; used to decide whether vectors are comparable

    def embed_documents(self, items: list[tuple[str, str]], *, personal: bool) -> list[list[float]]:
        """items = [(title, text)]"""
        ...

    def embed_query(self, text: str, *, personal: bool = False) -> list[float]: ...


def _normalise(v: list[float]) -> list[float]:
    n = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / n for x in v]


class LocalHashEmbedder:
    name = "local-hash"

    def __init__(self, dim: int):
        self.dim = dim

    def _vec(self, text: str) -> list[float]:
        v = [0.0] * self.dim
        for tok in _TOKEN.findall(text.lower()):
            h = int.from_bytes(hashlib.blake2b(tok.encode(), digest_size=8).digest(), "big")
            v[h % self.dim] += 1.0 if (h >> 63) & 1 else -1.0
        return _normalise(v)

    def embed_documents(self, items: list[tuple[str, str]], *, personal: bool) -> list[list[float]]:
        return [self._vec(f"{title} {text}") for title, text in items]

    def embed_query(self, text: str, *, personal: bool = False) -> list[float]:
        return self._vec(text)


class GeminiEmbedder:
    BATCH = 50  # UNVERIFIED: the docs state no per-call maximum; 50 keeps requests small
    MAX_ATTEMPTS = 3

    def __init__(self, api_keys: list[str], model: str, dim: int):
        from google import genai
        from google.genai import types

        if not api_keys:
            raise LLMUnavailable("GEMINI_API_KEYS is empty")
        self._types = types
        self._clients = [genai.Client(api_key=k) for k in api_keys]
        self.model = model
        self.dim = dim
        self.name = f"gemini:{model}:{dim}"

    def _embed(self, texts: list[str]) -> list[list[float]]:
        from google.genai import errors

        cfg = self._types.EmbedContentConfig(output_dimensionality=self.dim)
        last: Exception | None = None
        for attempt in range(self.MAX_ATTEMPTS):
            for idx, client in enumerate(self._clients):
                try:
                    # One Content per text: a bare list[str] was seen to come back as ONE
                    # embedding (treated as parts of a single Content). UNVERIFIED cause.
                    contents: Any = [
                        self._types.Content(parts=[self._types.Part(text=t)]) for t in texts
                    ]
                    res = client.models.embed_content(model=self.model, contents=contents, config=cfg)
                    vecs = [_normalise(list(e.values or [])) for e in (res.embeddings or [])]
                    if len(vecs) != len(texts):
                        if len(texts) == 1:
                            raise LLMError("Embedding count mismatch")
                        return [v for t in texts for v in self._embed([t])]
                    return vecs
                except errors.APIError as exc:
                    last = exc
                    log.warning("embed error key=%d code=%s", idx, getattr(exc, "code", None))
                except Exception as exc:
                    last = exc
                    log.warning("embed transport error key=%d type=%s", idx, type(exc).__name__)
            time.sleep(min(2**attempt, 8))
        raise LLMError("Embedding API unavailable") from last

    def embed_documents(self, items: list[tuple[str, str]], *, personal: bool) -> list[list[float]]:
        check_policy(personal)
        out: list[list[float]] = []
        for i in range(0, len(items), self.BATCH):
            chunk = [f"title: {t or 'none'} | text: {x}" for t, x in items[i : i + self.BATCH]]
            out.extend(self._embed(chunk))
        return out

    def embed_query(self, text: str, *, personal: bool = False) -> list[float]:
        check_policy(personal)
        return self._embed([f"task: search result | query: {text}"])[0]


_override: Embedder | None = None


def set_embedder(e: Embedder | None) -> None:
    global _override
    _override = e
    _build.cache_clear()


@lru_cache
def _build() -> Embedder:
    s = get_settings()
    if s.embeddings_provider == "gemini" and s.gemini_keys:
        return GeminiEmbedder(s.gemini_keys, s.embedding_model, s.embedding_dim)
    return LocalHashEmbedder(s.embedding_dim)


def get_embedder() -> Embedder:
    return _override if _override is not None else _build()
