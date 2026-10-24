"""Parsers produce exact locations and never cross page/slide/sheet/section boundaries."""

from __future__ import annotations

import io

import pytest

from api.parsing import ParseError, UnsupportedFile, extract_passages
from api.parsing.extract import email_passages, meeting_passages, note_passages


def make_pdf(pages: list[str]) -> bytes:
    """Minimal hand-written PDF: one Helvetica text line per page ('' = page with no text layer)."""
    objs: list[bytes] = []
    n = len(pages)
    kids = " ".join(f"{4 + 2 * i} 0 R" for i in range(n))
    objs.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objs.append(f"<< /Type /Pages /Kids [{kids}] /Count {n} >>".encode())
    objs.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    for i, text in enumerate(pages):
        content = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode() if text else b""
        objs.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents {5 + 2 * i} 0 R "
            f"/Resources << /Font << /F1 3 0 R >> >> >>".encode()
        )
        objs.append(b"<< /Length %d >>\nstream\n" % len(content) + content + b"\nendstream")
    out = io.BytesIO()
    out.write(b"%PDF-1.4\n")
    offsets = []
    for i, body in enumerate(objs, start=1):
        offsets.append(out.tell())
        out.write(f"{i} 0 obj\n".encode() + body + b"\nendobj\n")
    xref = out.tell()
    out.write(f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode())
    for off in offsets:
        out.write(f"{off:010d} 00000 n \n".encode())
    out.write(f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())
    return out.getvalue()


def test_pdf_per_page_locations() -> None:
    ps = extract_passages(make_pdf(["Alpha page one text", "Beta page two text"]), "x.pdf")
    assert [(p.location, p.text) for p in ps] == [("p. 1", "Alpha page one text"), ("p. 2", "Beta page two text")]
    assert [p.position for p in ps] == [0, 1]


def test_pdf_without_text_layer_needs_ocr() -> None:
    with pytest.raises(ParseError, match="needs OCR"):
        extract_passages(make_pdf(["", ""]), "scan.pdf")


def test_broken_file_raises_parse_error_without_content() -> None:
    with pytest.raises(ParseError) as err:
        extract_passages(b"secret words not a pdf", "broken.pdf")
    assert "secret" not in str(err.value)
    with pytest.raises(UnsupportedFile):
        extract_passages(b"x", "image.png")


def test_docx_sections_and_paragraphs() -> None:
    import docx

    d = docx.Document()
    d.add_paragraph("Intro line before any heading")
    d.add_heading("Valuation", level=1)
    d.add_paragraph("First valuation paragraph.")
    d.add_paragraph("Second valuation paragraph.")
    d.add_heading("Risks", level=2)
    d.add_paragraph("Only risk paragraph.")
    buf = io.BytesIO()
    d.save(buf)
    ps = extract_passages(buf.getvalue(), "notes.docx")
    locs = [p.location for p in ps]
    assert locs == ["para 1", 'Section "Valuation" › para 1–2', 'Section "Risks" › para 1']
    assert "Risks" not in ps[1].text and "Only risk" not in ps[1].text


def test_pptx_per_slide_with_notes() -> None:
    from pptx import Presentation

    prs = Presentation()
    for i, title in enumerate(["Opening slide", "Second slide"]):
        s = prs.slides.add_slide(prs.slide_layouts[1])
        s.shapes.title.text = title
        if i == 1:
            s.notes_slide.notes_text_frame.text = "Speaker note here"
    buf = io.BytesIO()
    prs.save(buf)
    ps = extract_passages(buf.getvalue(), "deck.pptx")
    assert [p.location for p in ps] == ["Slide 1", "Slide 2"]
    assert "Speaker note here" in ps[1].text and "Opening" not in ps[1].text


def test_xlsx_per_sheet_row_blocks() -> None:
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.title = "Ratios"
    ws.append(["Ratio", "FY25"])
    ws.append(["Current ratio", 1.4])
    ws2 = wb.create_sheet("Notes")
    ws2.append(["hello sheet two"])
    buf = io.BytesIO()
    wb.save(buf)
    ps = extract_passages(buf.getvalue(), "r.xlsx")
    assert [p.location for p in ps] == ['Sheet "Ratios", rows 1–2', 'Sheet "Notes", rows 1–1']
    assert "Current ratio | 1.4" in ps[0].text and "hello" not in ps[0].text


def test_markdown_headings_are_boundaries_and_long_text_is_chunked() -> None:
    md = "# One\nalpha beta\n# Two\ngamma delta\n"
    ps = extract_passages(md.encode(), "n.md")
    assert [p.location for p in ps] == ["lines 1–2", "lines 3–4"]
    long = "\n".join(" ".join(f"w{i}_{j}" for j in range(25)) for i in range(48))  # 1,200 words
    ps = extract_passages(long.encode(), "n.txt")
    assert len(ps) >= 3
    assert all(len(p.text.split()) <= 500 for p in ps)
    # ~50-token overlap: the next block starts with the previous block's last 2 lines (25 words each)
    assert ps[0].text.splitlines()[-2:] == ps[1].text.splitlines()[:2]
    assert ps[1].location == "lines 19–38"


def test_email_meeting_note_locations() -> None:
    e = email_passages("Updated CV", "Placement Cell", "18 Oct 2026", "Body text")
    assert e[0].location == 'Email "Updated CV" · Placement Cell · 18 Oct 2026'
    m = meeting_passages("DCF", "16 Oct 2026", [("Discussion", "a b"), ("Next steps", "c d")])
    assert [p.location for p in m] == ['Meeting "DCF" · 16 Oct 2026 › Discussion',
                                      'Meeting "DCF" · 16 Oct 2026 › Next steps']
    n = note_passages("Ideas", "1 Oct 2026", "text")
    assert n[0].location == 'Note "Ideas" · 1 Oct 2026'
