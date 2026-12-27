"""
md_to_pdf.py -- tiny markdown -> PDF renderer (reportlab) for the CFO memo and report.

Supports what our documents use: # / ## / ### headings, paragraphs, - bullets, 1. numbered items, pipe tables,
**bold**, *italic*, `code`, --- rules. DejaVu fonts are used so that the rupee sign and the minus sign render correctly.
render(markdown_text, out_path, footer, compact=False): compact=True gives the dense one-page memo layout.
"""
import re
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import HRFlowable, ListFlowable, ListItem, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle, KeepTogether

BASE_COMPACT = 9.8
FONT_DIR = Path("/usr/share/fonts/truetype/dejavu")
for name, f in [("DV", "DejaVuSans.ttf"), ("DV-B", "DejaVuSans-Bold.ttf"), ("DV-I", "DejaVuSans-Oblique.ttf"), ("DV-BI", "DejaVuSans-BoldOblique.ttf"), ("DV-M", "DejaVuSansMono.ttf")]:
    pdfmetrics.registerFont(TTFont(name, str(FONT_DIR / f)))
pdfmetrics.registerFontFamily("DV", normal="DV", bold="DV-B", italic="DV-I", boldItalic="DV-BI")

INK, ACCENT, LIGHT, RULE = colors.HexColor("#1F2430"), colors.HexColor("#4B3F9E"), colors.HexColor("#F1F2F8"), colors.HexColor("#C9CDD8")


def inline(text):
    t = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    t = re.sub(r"`([^`]+)`", r'<font name="DV-M">\1</font>', t)
    t = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", t)
    t = re.sub(r"(?<![\w*])\*([^*\n]+)\*(?![\w*])", r"<i>\1</i>", t)
    return t


def styles(compact):
    base = BASE_COMPACT if compact else 9.2
    lead = base * 1.28
    s = dict(
        body=ParagraphStyle("body", fontName="DV", fontSize=base, leading=lead, textColor=INK, alignment=TA_LEFT, spaceAfter=base * 0.45),
        h1=ParagraphStyle("h1", fontName="DV-B", fontSize=base * (1.55 if compact else 1.9), leading=base * 2.0, textColor=ACCENT, spaceAfter=base * 0.5),
        h2=ParagraphStyle("h2", keepWithNext=1, fontName="DV-B", fontSize=base * (1.12 if compact else 1.3), leading=base * 1.5, textColor=ACCENT, spaceBefore=base * (0.5 if compact else 1.0), spaceAfter=base * 0.3),
        h3=ParagraphStyle("h3", keepWithNext=1, fontName="DV-B", fontSize=base * 1.05, leading=base * 1.4, textColor=INK, spaceBefore=base * 0.5, spaceAfter=base * 0.2),
        cell=ParagraphStyle("cell", fontName="DV", fontSize=base * 0.88, leading=base * 1.12, textColor=INK),
        cellb=ParagraphStyle("cellb", fontName="DV-B", fontSize=base * 0.88, leading=base * 1.12, textColor=colors.white),
        bullet=ParagraphStyle("bullet", fontName="DV", fontSize=base, leading=lead, textColor=INK, spaceAfter=base * 0.15),
    )
    return s


def build_table(rows, st, width):
    header, body = rows[0], rows[1:]
    ncol = len(header)
    lens = [max(len(re.sub(r"[*`]", "", str(r[i]))) for r in rows if i < len(r)) for i in range(ncol)]
    longest_word = [max((len(wd) for r in rows if i < len(r) for wd in re.sub(r"[*`]", "", str(r[i])).split()), default=1) for i in range(ncol)]
    w = [max(min(max(l, 6), 38), lw * 1.15 + 2) for l, lw in zip(lens, longest_word)]     # never narrower than the longest word
    colw = [width * x / sum(w) for x in w]
    data = [[Paragraph(inline(c), st["cellb"]) for c in header]] + [[Paragraph(inline(c), st["cell"]) for c in (r + [""] * (ncol - len(r)))[:ncol]] for r in body]
    t = Table(data, colWidths=colw, repeatRows=1)
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), ACCENT), ("VALIGN", (0, 0), (-1, -1), "TOP"), ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT]),
                           ("LINEBELOW", (0, 0), (-1, -1), 0.25, RULE), ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3),
                           ("TOPPADDING", (0, 0), (-1, -1), 1.6 if st["cell"].fontSize < 8 else 2.4), ("BOTTOMPADDING", (0, 0), (-1, -1), 1.6 if st["cell"].fontSize < 8 else 2.4)]))
    return t


def render(md, out_path, footer, compact=False):
    st = styles(compact)
    margin = (11 if compact else 17) * mm
    doc = SimpleDocTemplate(str(out_path), pagesize=A4, leftMargin=margin, rightMargin=margin, topMargin=margin * (0.9 if compact else 1.0), bottomMargin=margin * (1.0 if compact else 1.15),
                            title=footer, author="Zippto Night Owl analysis")
    width = A4[0] - 2 * margin
    flow, lines, i = [], md.split("\n"), 0
    para = []

    def flush():
        nonlocal para
        if para:
            flow.append(Paragraph(inline(" ".join(para)), st["body"])); para = []

    while i < len(lines):
        ln = lines[i].rstrip()
        if not ln.strip():
            flush(); i += 1; continue
        if ln.startswith("|"):
            flush(); rows = []
            while i < len(lines) and lines[i].startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if not all(re.fullmatch(r":?-{3,}:?", c) for c in cells): rows.append(cells)
                i += 1
            flow.append(build_table(rows, st, width)); flow.append(Spacer(1, 4)); continue
        m = re.match(r"(#{1,3}) (.*)", ln)
        if m:
            flush(); flow.append(Paragraph(inline(m.group(2)), st["h" + str(len(m.group(1)))]))
            if len(m.group(1)) == 1: flow.append(HRFlowable(width="100%", thickness=0.8, color=ACCENT, spaceAfter=4))
            i += 1; continue
        if ln.strip() == "---":
            flush(); flow.append(HRFlowable(width="100%", thickness=0.5, color=RULE, spaceBefore=3, spaceAfter=3)); i += 1; continue
        mb = re.match(r"\s*(-|\d+\.) (.*)", ln)
        if mb:
            flush(); numbered = mb.group(1) != "-"; items = []
            while i < len(lines):
                mm_ = re.match(r"\s*(-|\d+\.) (.*)", lines[i].rstrip())
                if mm_ and ((mm_.group(1) != "-") == numbered): items.append(mm_.group(2)); i += 1
                elif lines[i].startswith("   ") and items and lines[i].strip(): items[-1] += " " + lines[i].strip(); i += 1
                else: break
            flow.append(ListFlowable([ListItem(Paragraph(inline(t), st["bullet"]), leftIndent=11) for t in items], bulletType="1" if numbered else "bullet",
                                     bulletFontName="DV", bulletFontSize=st["bullet"].fontSize, leftIndent=11, start=1 if numbered else "•"))
            flow.append(Spacer(1, 2)); continue
        para.append(ln.strip()); i += 1
    flush()

    def footer_cb(canvas, d):
        canvas.saveState(); canvas.setFont("DV", 6.8); canvas.setFillColor(colors.HexColor("#6B7280"))
        canvas.drawString(margin, 7 * mm, footer); canvas.drawRightString(A4[0] - margin, 7 * mm, f"page {d.page}"); canvas.restoreState()
    doc.build(flow, onFirstPage=footer_cb, onLaterPages=footer_cb)
