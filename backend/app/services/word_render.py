"""Convert LLM-generated resume Markdown to a .docx Word document.

Pure Python — uses python-docx only (no system dependencies).
Works identically on Windows, macOS, and Linux.
"""
from __future__ import annotations

import io
import re

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.oxml import OxmlElement
from docx.shared import Inches, Pt, RGBColor

# ── Colours (match the PDF renderer palette) ──────────────────────────────────
_C_ACCENT = RGBColor(0x4F, 0x52, 0xE0)   # indigo
_C_NAME   = RGBColor(0x0F, 0x0F, 0x1A)   # near-black
_C_DARK   = RGBColor(0x1C, 0x1C, 0x2E)
_C_BODY   = RGBColor(0x37, 0x41, 0x51)
_C_MUTED  = RGBColor(0x6B, 0x72, 0x80)


# ── Inline markdown → runs ────────────────────────────────────────────────────
def _add_runs(para, text: str, base_bold=False, base_italic=False,
              color=None) -> None:
    """Parse **bold** and *italic* in text and add as Word runs."""
    pattern = re.compile(r"(\*\*(.+?)\*\*|\*([^*]+?)\*)")
    last = 0
    for m in pattern.finditer(text):
        if m.start() > last:
            _plain_run(para, text[last:m.start()], base_bold, base_italic, color)
        if m.group(2):          # **bold**
            _plain_run(para, m.group(2), True, base_italic, color)
        elif m.group(3):        # *italic*
            _plain_run(para, m.group(3), base_bold, True, color)
        last = m.end()
    if last < len(text):
        _plain_run(para, text[last:], base_bold, base_italic, color)


def _plain_run(para, text: str, bold=False, italic=False, color=None):
    run = para.add_run(text)
    run.bold = bold
    run.italic = italic
    if color:
        run.font.color.rgb = color


# ── Horizontal rule (border below paragraph) ──────────────────────────────────
def _add_bottom_border(para, color="4F52E0", size="6"):
    """Add a coloured bottom border to a paragraph (simulates a section rule)."""
    pPr = para._p.get_or_add_pPr()
    pBdr = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), size)
    bottom.set(qn("w:space"), "4")
    bottom.set(qn("w:color"), color)
    pBdr.append(bottom)
    pPr.append(pBdr)


# ── Main renderer ─────────────────────────────────────────────────────────────
def markdown_to_docx(markdown_text: str) -> bytes:
    """Convert resume Markdown (as produced by the LLM tailor prompt) to .docx bytes."""
    doc = Document()

    # Page margins
    for section in doc.sections:
        section.left_margin   = Inches(0.75)
        section.right_margin  = Inches(0.75)
        section.top_margin    = Inches(0.60)
        section.bottom_margin = Inches(0.60)

    # Remove default empty paragraph that python-docx adds
    for el in list(doc.element.body):
        doc.element.body.remove(el)

    lines = markdown_text.splitlines()
    last_h3_idx = -99

    for idx, raw in enumerate(lines):
        line = raw.strip()

        # ── blank ─────────────────────────────────────────────────────────────
        if not line:
            continue

        # ── H1 — candidate name ───────────────────────────────────────────────
        if line.startswith("# "):
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.space_after = Pt(2)
            run = p.add_run(line[2:].strip())
            run.bold = True
            run.font.size = Pt(20)
            run.font.color.rgb = _C_NAME
            continue

        # ── H2 — section heading ──────────────────────────────────────────────
        if line.startswith("## "):
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(10)
            p.paragraph_format.space_after  = Pt(2)
            run = p.add_run(line[3:].strip().upper())
            run.bold = True
            run.font.size = Pt(9.5)
            run.font.color.rgb = _C_ACCENT
            _add_bottom_border(p)
            continue

        # ── H3 — job / school title ───────────────────────────────────────────
        if line.startswith("### "):
            last_h3_idx = idx
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(6)
            p.paragraph_format.space_after  = Pt(1)
            _add_runs(p, line[4:].strip(), base_bold=True, color=_C_DARK)
            continue

        # ── bullet point ──────────────────────────────────────────────────────
        if re.match(r"^[-*•+] ", line):
            p = doc.add_paragraph(style="List Bullet")
            p.paragraph_format.space_after = Pt(1)
            _add_runs(p, line[2:].strip(), color=_C_BODY)
            # Set bullet font size
            for run in p.runs:
                run.font.size = Pt(9.5)
            continue

        # ── numbered list ─────────────────────────────────────────────────────
        m = re.match(r"^\d+[.)]\s+(.*)", line)
        if m:
            p = doc.add_paragraph(style="List Number")
            p.paragraph_format.space_after = Pt(1)
            _add_runs(p, m.group(1), color=_C_BODY)
            for run in p.runs:
                run.font.size = Pt(9.5)
            continue

        # ── lines with "|" — contact info or job meta ─────────────────────────
        if "|" in line:
            p = doc.add_paragraph()
            p.paragraph_format.space_after = Pt(1)
            if idx - last_h3_idx <= 3:
                # job meta (location | dates) — italic, muted
                p.paragraph_format.space_before = Pt(0)
                _add_runs(p, line, base_italic=True, color=_C_MUTED)
                for run in p.runs:
                    run.font.size = Pt(9)
            else:
                # contact line — centered, muted
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                _add_runs(p, line, color=_C_MUTED)
                for run in p.runs:
                    run.font.size = Pt(9)
            continue

        # ── email / URL contact lines ─────────────────────────────────────────
        if "@" in line or line.startswith("http"):
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.space_after = Pt(2)
            _add_runs(p, line, color=_C_MUTED)
            for run in p.runs:
                run.font.size = Pt(9)
            continue

        # ── skills line: **Category**: items ─────────────────────────────────
        m = re.match(r"^\*\*(.+?)\*\*:\s*(.*)", line)
        if m:
            p = doc.add_paragraph()
            p.paragraph_format.space_after = Pt(1)
            _add_runs(p, f"**{m.group(1)}:** {m.group(2)}", color=_C_BODY)
            for run in p.runs:
                run.font.size = Pt(9.5)
            continue

        # ── default body text ─────────────────────────────────────────────────
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(2)
        _add_runs(p, line, color=_C_BODY)
        for run in p.runs:
            run.font.size = Pt(9.5)

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()
