"""Evidence gate shared by FIND answers, Key points and Talking points.

A quote counts only if it is an exact substring of the cited passage's text after normalising
whitespace and curly/straight quotes ONLY (docs/BUILD_PROMPTS.md PROMPT 2 Step F). Nothing else is
forgiven: no case folding, no punctuation removal, no fuzzy matching.
"""

from __future__ import annotations

import re

_WS = re.compile(r"\s+")
_QUOTES = str.maketrans({"‘": "'", "’": "'", "‚": "'", "‛": "'",
                         "“": '"', "”": '"', "„": '"', "‟": '"',
                         "′": "'", "″": '"'})


def normalise(text: str) -> str:
    return _WS.sub(" ", text.translate(_QUOTES)).strip()


def verify_quote(quote: str, passage_text: str) -> bool:
    q = normalise(quote)
    return bool(q) and q in normalise(passage_text)


def quote_word_count(quote: str) -> int:
    return len(normalise(quote).split(" ")) if normalise(quote) else 0
