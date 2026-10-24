"""Text extraction with exact source locations. Shared by the API (Drive/Gmail attachments) and the
laptop helper (agent/), so every passage carries the same location format.

Contract (implemented in api/parsing/extract.py by the FIND feature):

    extract_passages(data: bytes, filename: str, mime: str | None = None) -> list[ParsedPassage]

Passage rules (docs/BUILD_PROMPTS.md PROMPT 2 Step B): about 300–500 tokens with ~50 tokens overlap,
never crossing a PDF page, slide, sheet, email message, meeting section or note. Location formats:
  PDF `p. 7` · DOCX `Section "Valuation" › para 3` · PPTX `Slide 12` · XLSX `Sheet "Ratios", rows 2–40`
  TXT/MD/CSV `lines 120–160` · Email `Email "<subject>" · <sender> · <date>`
  Granola `Meeting "<title>" · <date> › <section>` · Keep `Note "<title>" · <date>`
Raises UnsupportedFile for types we don't parse and ParseError for broken files (message never
contains file content).
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ParsedPassage:
    location: str
    text: str
    position: int  # order within the document, 0-based


class UnsupportedFile(ValueError):
    pass


class ParseError(ValueError):
    pass


SUPPORTED_EXTENSIONS = (".pdf", ".docx", ".pptx", ".xlsx", ".txt", ".md", ".csv")


def extract_passages(data: bytes, filename: str, mime: str | None = None) -> list[ParsedPassage]:
    from api.parsing.extract import extract_passages as _impl

    return _impl(data, filename, mime)
