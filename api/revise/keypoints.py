"""Cited Key points / Talking points (PROMPT 4 Steps C and D.5).

One LLM call (tier "smart") over a CAPPED set of the pack's passages. Cap: at most 20 passages,
chosen round-robin across the pack's documents in pack order (oldest session first), so every
session/document contributes before any document gets a second passage ("coverage across
sessions"). Output: up to 10 bullets {text, passage_id, quote}. Each bullet is kept only if its
passage_id is one we sent AND its quote is an exact substring of that passage (api.find.verify).
Fewer than 3 survivors -> no group at all. If any input passage is from a real source and the data
policy blocks personal text, the call is skipped silently (the pack still works without it).
"""

from __future__ import annotations

import logging
from collections.abc import Sequence

from pydantic import BaseModel, Field

from api.find.verify import verify_quote
from api.llm import LLMError, get_llm
from api.models import Document, Passage
from api.schemas import DescField, DescLink, DescQuote, Description, ItemOut

log = logging.getLogger("cos.revise")

PASSAGE_CAP = 20
MAX_BULLETS = 10
MIN_BULLETS = 3

SYSTEM = (
    "You write short revision bullets for a student, using ONLY the passages given. "
    "Each bullet: one sentence of at most 20 words, plus the id of the ONE passage that supports it "
    "and a verbatim quote (5-25 words) copied exactly, character for character, from that passage. "
    "Never add facts that are not in the passages. Return at most 10 bullets."
)


class Bullet(BaseModel):
    text: str
    passage_id: str
    quote: str


class BulletsOut(BaseModel):
    bullets: list[Bullet] = Field(default_factory=list)


def select_passages(docs: Sequence[Document], cap: int = PASSAGE_CAP) -> list[tuple[Document, Passage]]:
    """Round-robin across documents (in the order given) until the cap is reached."""
    queues = [(d, list(d.passages)) for d in docs if d.passages]
    out: list[tuple[Document, Passage]] = []
    depth = 0
    while len(out) < cap and any(depth < len(ps) for _, ps in queues):
        for d, ps in queues:
            if depth < len(ps) and len(out) < cap:
                out.append((d, ps[depth]))
        depth += 1
    return out


def cited_bullets(docs: Sequence[Document], *, purpose: str, topic: str) -> list[ItemOut]:
    """Verified bullet rows (kind "keypoint"), or [] when fewer than MIN_BULLETS survive."""
    chosen = select_passages(docs)
    if not chosen:
        return []
    by_ref = {p.ref: (d, p) for d, p in chosen}
    personal = any(d.source_type != "fixture" for d, _ in chosen)
    prompt = f"Topic: {topic}\n\nPassages:\n" + "\n\n".join(
        f"[{p.ref}] {d.title} · {p.location}\n{p.text}" for d, p in chosen
    )
    try:
        out = get_llm().generate_json(purpose=purpose, system=SYSTEM, prompt=prompt, schema=BulletsOut,
                                      personal=personal, tier="smart")
    except LLMError as exc:  # includes PersonalDataBlocked and LLMUnavailable
        log.info("%s skipped passages=%d type=%s", purpose, len(chosen), type(exc).__name__)
        return []
    rows: list[ItemOut] = []
    seen: set[str] = set()
    for i, b in enumerate(out.bullets[:MAX_BULLETS]):
        hit = by_ref.get(b.passage_id.strip())
        text = " ".join(b.text.split())
        if hit is None or not text or text.lower() in seen or not verify_quote(b.quote, hit[1].text):
            continue
        seen.add(text.lower())
        d, p = hit
        laptop = d.source_type == "laptop"
        rows.append(ItemOut(
            id=f"kp_{p.id}_{i}", kind="keypoint", title=text, fixture=d.source_type == "fixture",
            description=Description(
                fields=[DescField(label="From", value=f"{d.title} · {p.location}")],
                quotes=[DescQuote(text=" ".join(b.quote.split()), doc_title=d.title, location=p.location,
                                  link=None if laptop else d.link, laptop_only=laptop)],
                links=[DescLink(label="On your laptop", laptop_path=d.path)] if laptop
                else ([DescLink(label="Open", url=d.link)] if d.link else []),
                note="AI summary; the quote is checked word for word against the document.",
            ),
        ))
    log.info("%s bullets=%d kept=%d", purpose, len(out.bullets), len(rows))
    return rows if len(rows) >= MIN_BULLETS else []
