"""Minimal Markdown -> PDF for the bring-up guide (headings, paragraphs,
bullets, numbered lists, code blocks, simple tables, **bold**, `code`)."""
import re
import sys
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (ListFlowable, ListItem, Paragraph, Preformatted,
                                SimpleDocTemplate, Spacer, Table, TableStyle)

F = "/System/Library/Fonts/Supplemental/"
pdfmetrics.registerFont(TTFont("Arial", F + "Arial.ttf"))
pdfmetrics.registerFont(TTFont("Arial-Bold", F + "Arial Bold.ttf"))
pdfmetrics.registerFont(TTFont("Arial-Italic", F + "Arial Italic.ttf"))
pdfmetrics.registerFont(TTFont("Arial-BoldItalic", F + "Arial Bold Italic.ttf"))
pdfmetrics.registerFont(TTFont("Courier", F + "Courier New.ttf"))
from reportlab.lib.fonts import addMapping
addMapping("Arial", 0, 0, "Arial")
addMapping("Arial", 1, 0, "Arial-Bold")
addMapping("Arial", 0, 1, "Arial-Italic")
addMapping("Arial", 1, 1, "Arial-BoldItalic")

ACCENT = colors.HexColor("#1f4e79")
body = ParagraphStyle("body", fontName="Arial", fontSize=10.5, leading=15,
                      alignment=TA_LEFT, spaceAfter=6)
title = ParagraphStyle("title", parent=body, fontName="Arial-Bold",
                       fontSize=20, leading=25, textColor=ACCENT, spaceAfter=10)
h2 = ParagraphStyle("h2", parent=body, fontName="Arial-Bold", fontSize=14,
                    leading=18, textColor=ACCENT, spaceBefore=12, spaceAfter=6)
code = ParagraphStyle("code", fontName="Courier", fontSize=9, leading=12,
                      backColor=colors.HexColor("#f2f2f2"), borderPadding=6,
                      leftIndent=6, rightIndent=6, spaceBefore=4, spaceAfter=10)
cell = ParagraphStyle("cell", parent=body, fontSize=10, leading=13, spaceAfter=0)


def inline(s):
    s = escape(s)
    s = re.sub(r"`([^`]+)`",
               r'<font name="Courier" color="#7a2e00">\1</font>', s)
    s = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", s)
    return s


def build(md_path, pdf_path):
    lines = open(md_path, encoding="utf-8").read().splitlines()
    story, i = [], 0
    para, items, kind = [], [], None

    def flush_para():
        nonlocal para
        if para:
            story.append(Paragraph(inline(" ".join(para)), body))
            para = []

    def flush_list():
        nonlocal items, kind
        if items:
            story.append(ListFlowable(
                [ListItem(Paragraph(inline(t), body), leftIndent=14)
                 for t in items],
                bulletType="1" if kind == "ol" else "bullet",
                start="1" if kind == "ol" else "•",
                leftIndent=14, bulletFontName="Arial", bulletFontSize=10))
            items, kind = [], None

    while i < len(lines):
        ln = lines[i]
        if ln.startswith("```"):
            flush_para(); flush_list()
            j = i + 1
            buf = []
            while j < len(lines) and not lines[j].startswith("```"):
                buf.append(lines[j]); j += 1
            story.append(Preformatted("\n".join(buf), code))
            i = j + 1
            continue
        if ln.startswith("|"):
            flush_para(); flush_list()
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                cells = [c.strip() for c in lines[i].strip("|").split("|")]
                if not all(re.fullmatch(r"-+", c) for c in cells):
                    rows.append([Paragraph(inline(c), cell) for c in cells])
                i += 1
            t = Table(rows, colWidths=[95 * mm, 75 * mm])
            t.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#dce6f1")),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
            story.append(t)
            story.append(Spacer(1, 6))
            continue
        if ln.startswith("# "):
            flush_para(); flush_list()
            story.append(Paragraph(inline(ln[2:]), title))
        elif ln.startswith("## "):
            flush_para(); flush_list()
            story.append(Paragraph(inline(ln[3:]), h2))
        elif re.match(r"^- ", ln):
            flush_para()
            if kind not in (None, "ul"):
                flush_list()
            kind = "ul"; items.append(ln[2:])
        elif re.match(r"^\d+\. ", ln):
            flush_para()
            if kind not in (None, "ol"):
                flush_list()
            kind = "ol"; items.append(re.sub(r"^\d+\. ", "", ln))
        elif ln.startswith("  ") and items:
            items[-1] += " " + ln.strip()
        elif ln.strip() == "":
            flush_para(); flush_list()
        else:
            flush_list(); para.append(ln.strip())
        i += 1
    flush_para(); flush_list()

    def footer(c, d):
        c.saveState()
        c.setFont("Arial", 8)
        c.setFillColor(colors.grey)
        c.drawString(18 * mm, 10 * mm, "H108N NetBSD: οδηγός bring-up")
        c.drawRightString(A4[0] - 18 * mm, 10 * mm, str(d.page))
        c.restoreState()

    doc = SimpleDocTemplate(pdf_path, pagesize=A4, leftMargin=18 * mm,
                            rightMargin=18 * mm, topMargin=18 * mm,
                            bottomMargin=18 * mm,
                            title="Οδηγός bring-up H108N NetBSD")
    doc.build(story, onFirstPage=footer, onLaterPages=footer)


if __name__ == "__main__":
    build(sys.argv[1], sys.argv[2])
