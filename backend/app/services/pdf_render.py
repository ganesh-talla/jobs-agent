"""Convert LLM-generated resume Markdown to a single-page PDF.

Pure Python — uses ReportLab only (no system dependencies).
Works identically on Windows, macOS, and Linux.
"""
from __future__ import annotations

import io
import re
from typing import List

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import HRFlowable, Paragraph, SimpleDocTemplate, Spacer

# ── Colour palette ────────────────────────────────────────────────────────────
_ACCENT  = colors.HexColor("#4F52E0")   # indigo — section headers / rules
_NAME    = colors.HexColor("#0f0f1a")   # near-black for the candidate's name
_DARK    = colors.HexColor("#1c1c2e")   # job titles, bold labels
_BODY    = colors.HexColor("#374151")   # body text
_MUTED   = colors.HexColor("#6B7280")   # contact info, dates, locations


# ── Style definitions ─────────────────────────────────────────────────────────
def _build_styles() -> dict:
    return {
        "name": ParagraphStyle(
            "Name",
            fontName="Helvetica-Bold",
            fontSize=20,
            leading=24,
            textColor=_NAME,
            alignment=TA_CENTER,
            spaceAfter=3,
        ),
        "contact": ParagraphStyle(
            "Contact",
            fontName="Helvetica",
            fontSize=9,
            leading=12,
            textColor=_MUTED,
            alignment=TA_CENTER,
            spaceAfter=4,
        ),
        "section": ParagraphStyle(
            "Section",
            fontName="Helvetica-Bold",
            fontSize=9.5,
            leading=12,
            textColor=_ACCENT,
            spaceBefore=10,
            spaceAfter=3,
            letterSpacing=1.0,
        ),
        "job_title": ParagraphStyle(
            "JobTitle",
            fontName="Helvetica-Bold",
            fontSize=10,
            leading=13,
            textColor=_DARK,
            spaceBefore=5,
            spaceAfter=1,
        ),
        "job_meta": ParagraphStyle(
            "JobMeta",
            fontName="Helvetica-Oblique",
            fontSize=9,
            leading=11,
            textColor=_MUTED,
            spaceAfter=2,
        ),
        "bullet": ParagraphStyle(
            "Bullet",
            fontName="Helvetica",
            fontSize=9.5,
            leading=13,
            textColor=_BODY,
            leftIndent=14,
            firstLineIndent=-9,
            spaceAfter=1,
        ),
        "body": ParagraphStyle(
            "Body",
            fontName="Helvetica",
            fontSize=9.5,
            leading=13,
            textColor=_BODY,
            spaceAfter=2,
        ),
    }


# ── Text helpers ──────────────────────────────────────────────────────────────
def _esc(text: str) -> str:
    """Escape XML special characters for ReportLab Paragraph."""
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _fmt(text: str) -> str:
    """Convert **bold** and *italic* markdown to ReportLab XML tags."""
    text = _esc(text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    text = re.sub(r"\*([^*]+?)\*",  r"<i>\1</i>", text)
    return text


# ── Main renderer ─────────────────────────────────────────────────────────────
def markdown_to_pdf(markdown_text: str) -> bytes:
    """Convert resume Markdown (as produced by the LLM tailor prompt) to PDF bytes."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=letter,
        leftMargin=0.65 * inch,
        rightMargin=0.65 * inch,
        topMargin=0.55 * inch,
        bottomMargin=0.55 * inch,
    )

    st = _build_styles()
    story: List = []

    lines = markdown_text.splitlines()
    last_h3_line = -99   # tracks proximity to the last ### heading (for meta detection)

    for idx, raw in enumerate(lines):
        line = raw.strip()

        # ── blank line ────────────────────────────────────────────────────────
        if not line:
            story.append(Spacer(1, 3))
            continue

        # ── H1 — candidate name ───────────────────────────────────────────────
        if line.startswith("# "):
            story.append(Paragraph(_esc(line[2:].strip()), st["name"]))
            continue

        # ── H2 — section heading ──────────────────────────────────────────────
        if line.startswith("## "):
            heading = line[3:].strip().upper()
            story.append(Paragraph(_esc(heading), st["section"]))
            story.append(HRFlowable(
                width="100%", thickness=0.6, color=_ACCENT, spaceAfter=4
            ))
            continue

        # ── H3 — job / school title ───────────────────────────────────────────
        if line.startswith("### "):
            last_h3_line = idx
            story.append(Paragraph(_fmt(line[4:].strip()), st["job_title"]))
            continue

        # ── bullet point ──────────────────────────────────────────────────────
        if re.match(r"^[-*•+] ", line):
            content = line[2:].strip()
            story.append(Paragraph(f"• {_fmt(content)}", st["bullet"]))
            continue

        # ── numbered list ─────────────────────────────────────────────────────
        m = re.match(r"^\d+[.)]\s+(.*)", line)
        if m:
            story.append(Paragraph(f"• {_fmt(m.group(1))}", st["bullet"]))
            continue

        # ── lines containing "|" — contact info or job meta ──────────────────
        if "|" in line:
            # Within 3 lines of a ### heading → treat as location/date meta
            if idx - last_h3_line <= 3:
                story.append(Paragraph(_fmt(line), st["job_meta"]))
            else:
                story.append(Paragraph(_esc(line), st["contact"]))
            continue

        # ── email / URL-only contact lines ────────────────────────────────────
        if "@" in line or line.startswith("http"):
            story.append(Paragraph(_esc(line), st["contact"]))
            continue

        # ── skills line: **Category**: items ─────────────────────────────────
        m = re.match(r"^\*\*(.+?)\*\*:\s*(.*)", line)
        if m:
            key = _esc(m.group(1))
            val = _fmt(m.group(2))
            story.append(Paragraph(f"<b>{key}:</b> {val}", st["body"]))
            continue

        # ── default body text ─────────────────────────────────────────────────
        story.append(Paragraph(_fmt(line), st["body"]))

    doc.build(story)
    return buf.getvalue()
