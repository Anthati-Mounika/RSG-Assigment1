"""Build README.pdf from README.md (so the two can never disagree).

Usage:  pip install reportlab   &&   python scripts/build_readme_pdf.py
Supports the small Markdown subset used in README.md: headings, paragraphs, bullets, numbered
lists, tables, fenced code blocks, **bold**, `code`.
"""
import os
import re
import sys
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (HRFlowable, KeepTogether, ListFlowable, ListItem, PageBreak, Paragraph,
                                Preformatted, SimpleDocTemplate, Spacer, Table, TableStyle)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ACCENT = colors.HexColor("#2b5fd9")
INK = colors.HexColor("#1c2430")
MUTED = colors.HexColor("#5b6675")
LINE = colors.HexColor("#dde2ea")
CODE_BG = colors.HexColor("#f3f5f8")
CODE_CHARS = 112          # wrap code lines here so they fit the page


def inline(text: str) -> str:
    text = escape(text)
    text = re.sub(r"`([^`]+)`", r'<font face="Courier" size="8.6" color="#9a2b5b">\1</font>', text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", text)
    return text


def wrap_code(lines):
    out = []
    for line in lines:
        while len(line) > CODE_CHARS:
            out.append(line[:CODE_CHARS] + "\\")
            line = "    " + line[CODE_CHARS:]
        out.append(line)
    return "\n".join(out)


def styles():
    base = getSampleStyleSheet()
    s = {}
    s["body"] = ParagraphStyle("body", parent=base["BodyText"], fontName="Helvetica", fontSize=9.6, leading=13.4,
                               textColor=INK, alignment=TA_LEFT, spaceAfter=5)
    s["h1"] = ParagraphStyle("h1", fontName="Helvetica-Bold", fontSize=21, leading=25, textColor=ACCENT, spaceAfter=4)
    s["h2"] = ParagraphStyle("h2", fontName="Helvetica-Bold", fontSize=14.5, leading=18, textColor=ACCENT,
                             spaceBefore=12, spaceAfter=5, keepWithNext=1)
    s["h3"] = ParagraphStyle("h3", fontName="Helvetica-Bold", fontSize=11.2, leading=14, textColor=INK,
                             spaceBefore=8, spaceAfter=3, keepWithNext=1)
    s["cell"] = ParagraphStyle("cell", parent=s["body"], fontSize=8.2, leading=10.4, spaceAfter=0)
    s["cellh"] = ParagraphStyle("cellh", parent=s["cell"], fontName="Helvetica-Bold", textColor=colors.white)
    s["quote"] = ParagraphStyle("quote", parent=s["body"], textColor=MUTED, leftIndent=8)
    s["code"] = ParagraphStyle("code", fontName="Courier", fontSize=6.9, leading=8.7, textColor=INK,
                               backColor=CODE_BG, borderPadding=(5, 6, 5, 6), spaceBefore=4, spaceAfter=9,
                               leftIndent=6, rightIndent=6)
    return s


def make_table(rows, st, width):
    header, body = rows[0], rows[1:]
    ncols = len(header)
    data = [[Paragraph(inline(c), st["cellh"]) for c in header]]
    data += [[Paragraph(inline(c), st["cell"]) for c in (r + [""] * ncols)[:ncols]] for r in body]
    lengths = [max(len(re.sub(r"[`*]", "", (r + [""] * ncols)[i])) for r in rows) for i in range(ncols)]
    weights = [min(max(n, 6), 70) ** 0.8 for n in lengths]
    widths = [width * w / sum(weights) for w in weights]
    table = Table(data, colWidths=widths, repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), ACCENT),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f6f8fb")]),
        ("GRID", (0, 0), (-1, -1), 0.4, LINE), ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
    return [table, Spacer(1, 8)]


def convert(md_lines, st, width):
    story, i = [], 0
    while i < len(md_lines):
        line = md_lines[i].rstrip("\n")
        if line.startswith("```"):
            i += 1
            block = []
            while i < len(md_lines) and not md_lines[i].startswith("```"):
                block.append(md_lines[i].rstrip("\n"))
                i += 1
            story.append(Preformatted(wrap_code(block), st["code"]))
        elif line.startswith("# "):
            story.append(Paragraph(inline(line[2:]), st["h1"]))
        elif line.startswith("## "):
            story.append(Paragraph(inline(line[3:]), st["h2"]))
            story.append(HRFlowable(width="100%", thickness=0.6, color=LINE, spaceAfter=4))
        elif line.startswith("### "):
            story.append(Paragraph(inline(line[4:]), st["h3"]))
        elif line.strip() == "---":
            pass
        elif line.startswith("|"):
            rows = []
            while i < len(md_lines) and md_lines[i].startswith("|"):
                cells = [c.strip() for c in md_lines[i].strip().strip("|").split("|")]
                if not all(re.fullmatch(r":?-{2,}:?", c) for c in cells):
                    rows.append(cells)
                i += 1
            story += make_table(rows, st, width)
            continue
        elif re.match(r"^(\*|-) ", line):
            items = []
            while i < len(md_lines) and re.match(r"^(\*|-) ", md_lines[i]):
                items.append(ListItem(Paragraph(inline(md_lines[i][2:].strip()), st["body"]), leftIndent=12))
                i += 1
            story.append(ListFlowable(items, bulletType="bullet", start="-", leftIndent=12, bulletFontSize=8))
            continue
        elif re.match(r"^\d+\. ", line):
            items = []
            while i < len(md_lines) and re.match(r"^\d+\. ", md_lines[i]):
                items.append(ListItem(Paragraph(inline(re.sub(r"^\d+\. ", "", md_lines[i]).strip()), st["body"]),
                                      leftIndent=16))
                i += 1
            story.append(ListFlowable(items, bulletType="1", leftIndent=16, bulletFontSize=8.5))
            continue
        elif line.startswith("> "):
            story.append(Paragraph(inline(line[2:]), st["quote"]))
        elif line.strip():
            para = [line.strip()]
            while i + 1 < len(md_lines) and md_lines[i + 1].strip() and not re.match(
                    r"^(```|#|\||\*|- |\d+\. |> )", md_lines[i + 1]):
                i += 1
                para.append(md_lines[i].strip())
            story.append(Paragraph(inline(" ".join(para)), st["body"]))
        i += 1
    return story


def footer(canvas, doc):
    canvas.saveState()
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(MUTED)
    canvas.drawString(18 * mm, 10 * mm, "AI Marketing Intelligence Assistant - SEO Audit - README")
    canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, f"Page {doc.page}")
    canvas.restoreState()


def main():
    src = os.path.join(ROOT, "README.md")
    out = os.path.join(ROOT, "README.pdf")
    with open(src, encoding="utf-8") as fh:
        lines = fh.readlines()
    st = styles()
    doc = SimpleDocTemplate(out, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm,
                            bottomMargin=18 * mm, title="AI Marketing Intelligence Assistant - README",
                            author="SEO Audit project")
    story = convert(lines, st, A4[0] - 36 * mm)
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    print("wrote", out)


if __name__ == "__main__":
    sys.exit(main())
