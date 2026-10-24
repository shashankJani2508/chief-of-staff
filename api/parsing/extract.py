"""Text extraction with exact locations (implements the api/parsing contract).

Why one module: the API (Drive/Gmail attachments) and the laptop helper must produce identical
location strings, so answers cite the same "p. 7" / "Slide 12" whichever path indexed the file.

Passages are ~300-500 whitespace tokens with ~50 tokens of overlap and NEVER cross a page, slide,
sheet, email message, meeting section or note: each of those units is chunked on its own.
Error messages never contain file content (they end up in Settings and logs).
"""

from __future__ import annotations

import io
import re
from collections.abc import Iterable

from api.config import PASSAGE_MAX_TOKENS, PASSAGE_OVERLAP_TOKENS
from api.parsing import ParsedPassage, ParseError, UnsupportedFile

_MD_HEADING = re.compile(r"^\s{0,3}#{1,6}\s+\S")


def _words(text: str) -> list[str]:
    return text.split()


def _chunk_text(text: str) -> list[str]:
    """Split one boundary unit into word windows (max tokens, overlap). Short text is kept verbatim."""
    words = _words(text)
    if not words:
        return []
    if len(words) <= PASSAGE_MAX_TOKENS:
        return [text.strip()]
    step = PASSAGE_MAX_TOKENS - PASSAGE_OVERLAP_TOKENS
    out: list[str] = []
    for start in range(0, len(words), step):
        out.append(" ".join(words[start : start + PASSAGE_MAX_TOKENS]))
        if start + PASSAGE_MAX_TOKENS >= len(words):
            break
    return out


def _line_blocks(
    lines: list[tuple[int, str]], *, boundary: re.Pattern[str] | None = None
) -> list[tuple[int, int, str]]:
    """Group numbered lines into (first, last, text) blocks of <= max tokens with ~overlap tokens.

    A line matching `boundary` (a markdown heading) always starts a new block, with no overlap
    carried across it. A single over-long line is word-split but keeps its line number.
    """
    blocks: list[tuple[int, int, str]] = []
    cur: list[tuple[int, str]] = []
    cur_words = 0

    def emit() -> None:
        if cur and any(t.strip() for _, t in cur):
            blocks.append((cur[0][0], cur[-1][0], "\n".join(t for _, t in cur).strip()))

    for num, line in lines:
        n = len(_words(line))
        if boundary is not None and boundary.match(line) and cur:
            emit()
            cur, cur_words = [], 0
        if n > PASSAGE_MAX_TOKENS:
            emit()
            cur, cur_words = [], 0
            for piece in _chunk_text(line):
                blocks.append((num, num, piece))
            continue
        if cur_words + n > PASSAGE_MAX_TOKENS and cur:
            emit()
            carry: list[tuple[int, str]] = []
            carry_words = 0
            for prev in reversed(cur):
                w = len(_words(prev[1]))
                if carry_words + w > PASSAGE_OVERLAP_TOKENS:
                    break
                carry.insert(0, prev)
                carry_words += w
            cur, cur_words = carry, carry_words
        cur.append((num, line))
        cur_words += n
    emit()
    return blocks


def _number(units: Iterable[tuple[str, str]]) -> list[ParsedPassage]:
    """[(location, text)] -> ParsedPassage list with 0-based positions, dropping empty text."""
    out: list[ParsedPassage] = []
    for location, text in units:
        if text.strip():
            out.append(ParsedPassage(location=location, text=text.strip(), position=len(out)))
    return out


# ---- per-format parsers -------------------------------------------------------------------------


def _pdf(data: bytes) -> list[ParsedPassage]:
    import pdfplumber

    units: list[tuple[str, str]] = []
    try:
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            for i, page in enumerate(pdf.pages, start=1):
                text = page.extract_text() or ""
                units.extend((f"p. {i}", chunk) for chunk in _chunk_text(text))
    except Exception as exc:
        raise ParseError(f"could not read PDF ({type(exc).__name__})") from None
    if not units:
        raise ParseError("no text layer (needs OCR)")
    return _number(units)


def _is_heading(style_name: str) -> bool:
    return style_name.startswith("Heading") or style_name == "Title"


def _docx(data: bytes) -> list[ParsedPassage]:
    import docx

    try:
        document = docx.Document(io.BytesIO(data))
        paras = [(p.style.name if p.style is not None else "", p.text) for p in document.paragraphs]
    except Exception as exc:
        raise ParseError(f"could not read DOCX ({type(exc).__name__})") from None

    # sections: (heading or None, [(para_no, text)])
    sections: list[tuple[str | None, list[tuple[int, str]]]] = [(None, [])]
    for style, text in paras:
        if _is_heading(style) and text.strip():
            sections.append((text.strip(), []))
            continue
        if text.strip():
            body = sections[-1][1]
            body.append((len(body) + 1, text))

    units: list[tuple[str, str]] = []
    for heading, body in sections:
        prefix = f'Section "{heading}" › ' if heading else ""
        for first, last, text in _line_blocks(body):
            para = f"para {first}" if first == last else f"para {first}–{last}"
            units.append((prefix + para, text))
    return _number(units)


def _pptx(data: bytes) -> list[ParsedPassage]:
    from pptx import Presentation

    units: list[tuple[str, str]] = []
    try:
        prs = Presentation(io.BytesIO(data))
        for i, slide in enumerate(prs.slides, start=1):
            parts = [s.text_frame.text for s in slide.shapes if getattr(s, "has_text_frame", False)]
            if slide.has_notes_slide and slide.notes_slide.notes_text_frame is not None:
                notes = slide.notes_slide.notes_text_frame.text
                if notes.strip():
                    parts.append("Notes: " + notes)
            text = "\n".join(p for p in parts if p.strip())
            units.extend((f"Slide {i}", chunk) for chunk in _chunk_text(text))
    except Exception as exc:
        raise ParseError(f"could not read PPTX ({type(exc).__name__})") from None
    return _number(units)


def _xlsx(data: bytes) -> list[ParsedPassage]:
    from openpyxl import load_workbook

    units: list[tuple[str, str]] = []
    try:
        wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        try:
            for ws in wb.worksheets:
                rows: list[tuple[int, str]] = []
                for r, values in enumerate(ws.iter_rows(values_only=True), start=1):
                    cells = ["" if v is None else str(v) for v in values]
                    if any(c.strip() for c in cells):
                        rows.append((r, " | ".join(cells).rstrip(" |")))
                for first, last, text in _line_blocks(rows):
                    units.append((f'Sheet "{ws.title}", rows {first}–{last}', text))
        finally:
            wb.close()
    except Exception as exc:
        raise ParseError(f"could not read XLSX ({type(exc).__name__})") from None
    return _number(units)


def _text(data: bytes, *, markdown: bool) -> list[ParsedPassage]:
    try:
        raw = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raw = data.decode("latin-1")
    lines = list(enumerate(raw.splitlines(), start=1))
    blocks = _line_blocks(lines, boundary=_MD_HEADING if markdown else None)
    return _number((f"lines {a}–{b}", t) for a, b, t in blocks)


def extract_passages(data: bytes, filename: str, mime: str | None = None) -> list[ParsedPassage]:
    name = filename.lower()
    if name.endswith(".pdf") or mime == "application/pdf":
        return _pdf(data)
    if name.endswith(".docx"):
        return _docx(data)
    if name.endswith(".pptx"):
        return _pptx(data)
    if name.endswith(".xlsx"):
        return _xlsx(data)
    if name.endswith((".txt", ".csv")):
        return _text(data, markdown=False)
    if name.endswith(".md"):
        return _text(data, markdown=True)
    raise UnsupportedFile("unsupported file type")


# ---- non-file sources (one boundary unit each) --------------------------------------------------


def email_passages(subject: str, sender: str, date_text: str, body: str) -> list[ParsedPassage]:
    loc = f'Email "{subject}" · {sender} · {date_text}'
    return _number((loc, chunk) for chunk in _chunk_text(body))


def meeting_passages(title: str, date_text: str, sections: list[tuple[str, str]]) -> list[ParsedPassage]:
    units: list[tuple[str, str]] = []
    for name, text in sections:
        loc = f'Meeting "{title}" · {date_text} › {name}'
        units.extend((loc, chunk) for chunk in _chunk_text(text))
    return _number(units)


def note_passages(title: str, date_text: str, text: str) -> list[ParsedPassage]:
    loc = f'Note "{title}" · {date_text}'
    return _number((loc, chunk) for chunk in _chunk_text(text))
