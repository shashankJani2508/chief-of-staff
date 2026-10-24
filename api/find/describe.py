"""AI description + tags per document (PROMPT 2 Step C): one fast LLM call per new/changed document.

Why: lets Shashank search by meaning ("the hospital ratio sheet") and lets REVISE group by course.
Grounding: describe only what the text shows; course/term/project are null unless explicit.
doc_type is validated in code. Stored encrypted in this app only, never written back to a source.
"""

from __future__ import annotations

from pydantic import BaseModel

from api.config import DESCRIPTION_EXCERPT_CHARS
from api.llm import get_llm
from api.models import DOC_TYPES

SYSTEM = (
    "You describe one document for a private search index.\n"
    "Describe ONLY what the title and text show. Never guess.\n"
    '"description": 1-2 short sentences saying what the document is and what it covers.\n'
    f'"doc_type": exactly one of: {", ".join(DOC_TYPES)}.\n'
    '"course", "term", "project": copy them only if the title or text states them clearly; '
    "otherwise null. Never infer them.\n"
    "Return JSON only."
)


class DescribeOut(BaseModel):
    description: str
    doc_type: str
    course: str | None = None
    term: str | None = None
    project: str | None = None


def describe(title: str, text: str, *, personal: bool) -> DescribeOut:
    """Raises PersonalDataBlocked / LLMError; the caller degrades (no description)."""
    prompt = f"Title: {title}\n\nText (first part):\n{text[:DESCRIPTION_EXCERPT_CHARS]}"
    out = get_llm().generate_json(
        purpose="describe_document", system=SYSTEM, prompt=prompt, schema=DescribeOut,
        personal=personal, tier="fast",
    )
    if out.doc_type not in DOC_TYPES:
        out.doc_type = "other"
    out.description = out.description.strip()[:400]
    for f in ("course", "term", "project"):
        v = getattr(out, f)
        setattr(out, f, (v.strip()[:160] or None) if isinstance(v, str) else None)
    return out
