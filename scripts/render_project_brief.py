#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
from html import escape
from pathlib import Path
import re

try:
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER, TA_LEFT
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.pdfdoc import PDFString
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import (
        BaseDocTemplate,
        Frame,
        KeepTogether,
        PageBreak,
        PageTemplate,
        Paragraph,
        Spacer,
        Table,
        TableStyle,
    )
except ImportError as exc:
    raise SystemExit(
        "ReportLab manque. Exécutez `python3 -m pip install -r requirements-docs.txt`."
    ) from exc


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "PROJECT_BRIEF.md"
OUTPUT = ROOT / "PROJECT_BRIEF.pdf"

NAVY = colors.HexColor("#102A43")
TEAL = colors.HexColor("#007C83")
CORAL = colors.HexColor("#D9553F")
INK = colors.HexColor("#1F2933")
MUTED = colors.HexColor("#526D82")
PALE = colors.HexColor("#F2F7F8")
PALE_TEAL = colors.HexColor("#E8F4F3")
LINE = colors.HexColor("#B8C8D1")


def register_fonts() -> None:
    font_dir = Path("/usr/share/fonts/truetype/dejavu")
    fonts = {
        "BriefSans": "DejaVuSans.ttf",
        "BriefSans-Bold": "DejaVuSans-Bold.ttf",
        "BriefMono": "DejaVuSansMono.ttf",
    }
    for name, filename in fonts.items():
        path = font_dir / filename
        if not path.exists():
            raise SystemExit(f"Police requise introuvable : {path}")
        pdfmetrics.registerFont(TTFont(name, path))


def inline(text: str) -> str:
    placeholders: list[str] = []

    def keep(value: str) -> str:
        placeholders.append(value)
        return f"@@P{len(placeholders) - 1}@@"

    text = re.sub(
        r"\[([^]]+)\]\((https?://[^)]+)\)",
        lambda match: keep(
            f'<link href="{escape(match.group(2), quote=True)}" color="#007C83">'
            f"{escape(match.group(1).replace('*', ''))}</link>"
        ),
        text,
    )
    text = re.sub(
        r"`([^`]+)`",
        lambda match: keep(f'<font name="BriefMono" size="8.2">{escape(match.group(1))}</font>'),
        text,
    )
    text = escape(text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", text)
    for index, value in enumerate(placeholders):
        text = text.replace(f"@@P{index}@@", value)
    return text


def build_styles() -> dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle(
            "Title",
            parent=base["Title"],
            fontName="BriefSans-Bold",
            fontSize=25,
            leading=30,
            alignment=TA_LEFT,
            textColor=colors.white,
            spaceAfter=12,
            letterSpacing=0,
        ),
        "meta": ParagraphStyle(
            "Meta",
            parent=base["Normal"],
            fontName="BriefSans-Bold",
            fontSize=9.2,
            leading=13,
            textColor=colors.HexColor("#D8E8EE"),
            spaceAfter=3,
        ),
        "h2": ParagraphStyle(
            "H2",
            parent=base["Heading2"],
            fontName="BriefSans-Bold",
            fontSize=15,
            leading=19,
            textColor=NAVY,
            spaceBefore=10,
            spaceAfter=7,
            keepWithNext=True,
            letterSpacing=0,
        ),
        "h3": ParagraphStyle(
            "H3",
            parent=base["Heading3"],
            fontName="BriefSans-Bold",
            fontSize=11.2,
            leading=14,
            textColor=TEAL,
            spaceBefore=7,
            spaceAfter=3,
            keepWithNext=True,
            letterSpacing=0,
        ),
        "body": ParagraphStyle(
            "Body",
            parent=base["BodyText"],
            fontName="BriefSans",
            fontSize=9.6,
            leading=13.5,
            textColor=INK,
            spaceAfter=6,
            alignment=TA_LEFT,
        ),
        "bullet": ParagraphStyle(
            "Bullet",
            parent=base["BodyText"],
            fontName="BriefSans",
            fontSize=9.2,
            leading=12.6,
            textColor=INK,
            leftIndent=0,
            firstLineIndent=0,
            spaceAfter=3,
        ),
        "callout": ParagraphStyle(
            "Callout",
            parent=base["BodyText"],
            fontName="BriefSans-Bold",
            fontSize=10.1,
            leading=14.5,
            textColor=NAVY,
            spaceAfter=0,
        ),
        "table_header": ParagraphStyle(
            "TableHeader",
            parent=base["BodyText"],
            fontName="BriefSans-Bold",
            fontSize=8.6,
            leading=11,
            textColor=colors.white,
        ),
        "table_body": ParagraphStyle(
            "TableBody",
            parent=base["BodyText"],
            fontName="BriefSans",
            fontSize=8.5,
            leading=11.2,
            textColor=INK,
        ),
        "footer": ParagraphStyle(
            "Footer",
            parent=base["BodyText"],
            fontName="BriefSans",
            fontSize=8.5,
            leading=10,
            textColor=MUTED,
        ),
    }


def table_widths(header: list[str], available: float) -> list[float]:
    first = header[0].lower()
    if first == "statut":
        return [available * 0.27, available * 0.12, available * 0.61]
    if first == "axe":
        return [available * 0.26, available * 0.19, available * 0.55]
    return [available / len(header)] * len(header)


def make_table(lines: list[str], styles: dict[str, ParagraphStyle], available: float) -> Table:
    rows: list[list[Paragraph]] = []
    for line in lines:
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if all(set(cell) <= {"-", ":"} for cell in cells):
            continue
        style = styles["table_header"] if not rows else styles["table_body"]
        rows.append([Paragraph(inline(cell), style) for cell in cells])

    table = Table(rows, colWidths=table_widths([cell.text for cell in rows[0]], available), repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), NAVY),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, PALE]),
                ("GRID", (0, 0), (-1, -1), 0.35, LINE),
                ("BOX", (0, 0), (-1, -1), 0.6, NAVY),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 7),
                ("RIGHTPADDING", (0, 0), (-1, -1), 7),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    return table


def parse_markdown(source: Path, styles: dict[str, ParagraphStyle], available: float) -> list[object]:
    story: list[object] = []
    lines = source.read_text(encoding="utf-8").splitlines()
    paragraph: list[str] = []
    i = 0

    def flush() -> None:
        if paragraph:
            story.append(Paragraph(inline(" ".join(paragraph)), styles["body"]))
            paragraph.clear()

    while i < len(lines):
        value = lines[i].strip()
        if not value:
            flush()
            i += 1
            continue
        if value == "<!-- pagebreak -->":
            flush()
            story.append(PageBreak())
            i += 1
            continue
        if value.startswith("| "):
            flush()
            table_lines: list[str] = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                table_lines.append(lines[i].strip())
                i += 1
            story.extend([make_table(table_lines, styles, available), Spacer(1, 5)])
            continue
        if value == "> [!IMPORTANT]":
            flush()
            i += 1
            callout: list[str] = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                callout.append(lines[i].strip().lstrip("> "))
                i += 1
            cell = Paragraph(inline(" ".join(callout)), styles["callout"])
            box = Table([[cell]], colWidths=[available])
            box.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, -1), PALE_TEAL),
                        ("BOX", (0, 0), (-1, -1), 0.7, TEAL),
                        ("LINEBEFORE", (0, 0), (0, -1), 4, CORAL),
                        ("LEFTPADDING", (0, 0), (-1, -1), 12),
                        ("RIGHTPADDING", (0, 0), (-1, -1), 12),
                        ("TOPPADDING", (0, 0), (-1, -1), 10),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
                    ]
                )
            )
            story.extend([box, Spacer(1, 6)])
            continue
        if value.startswith("# "):
            flush()
            story.append(Paragraph(inline(value[2:]), styles["title"]))
        elif value.startswith("## "):
            flush()
            story.append(Paragraph(inline(value[3:]), styles["h2"]))
        elif value.startswith("### "):
            flush()
            story.append(Paragraph(inline(value[4:]), styles["h3"]))
        elif value.startswith("**") and value.endswith("**"):
            flush()
            story.append(Paragraph(inline(value), styles["meta"]))
        elif re.match(r"^- ", value):
            flush()
            story.append(
                Paragraph(
                    f'<font color="#D9553F"><b>•</b></font>&nbsp;&nbsp;{inline(value[2:])}',
                    styles["bullet"],
                )
            )
        elif re.match(r"^\d+\. ", value):
            flush()
            number, content = value.split(". ", 1)
            story.append(
                Paragraph(
                    f'<font color="#007C83"><b>{number}.</b></font>&nbsp;&nbsp;{inline(content)}',
                    styles["bullet"],
                )
            )
        else:
            paragraph.append(value)
        i += 1
    flush()
    return story


def decorate(canvas, doc, source_hash: str) -> None:
    width, height = A4
    canvas.saveState()
    canvas.setAuthor("Badr Tajini")
    canvas.setTitle("Concevoir un outil de red teaming pour les applications LLM")
    canvas.setSubject("ECE - ING5 - Projet d'ingénierie 2026-2027")
    canvas.setCreator("scripts/render_project_brief.py")
    canvas.setKeywords(f"source-sha256:{source_hash}")
    canvas._doc.Catalog.Lang = PDFString("fr-FR")

    if doc.page == 1:
        canvas.setFillColor(NAVY)
        canvas.rect(0, height - 8.2 * cm, width, 8.2 * cm, fill=1, stroke=0)
        canvas.setFillColor(TEAL)
        canvas.rect(0, height - 8.28 * cm, width, 0.08 * cm, fill=1, stroke=0)
        canvas.setFillColor(CORAL)
        canvas.rect(1.8 * cm, height - 1.28 * cm, 1.3 * cm, 0.09 * cm, fill=1, stroke=0)
        canvas.setFont("BriefSans-Bold", 8.5)
        canvas.setFillColor(colors.HexColor("#D8E8EE"))
        canvas.drawRightString(width - 1.8 * cm, height - 1.35 * cm, "ECE · ING5 · 2026-2027")
    else:
        canvas.setFillColor(NAVY)
        canvas.rect(0, height - 1.55 * cm, width, 1.55 * cm, fill=1, stroke=0)
        canvas.setFont("BriefSans-Bold", 8.5)
        canvas.setFillColor(colors.white)
        canvas.drawString(1.8 * cm, height - 1.0 * cm, "ECE · ING5")
        canvas.drawRightString(width - 1.8 * cm, height - 1.0 * cm, "RED TEAMING DÉFENSIF DES APPLICATIONS LLM")

    canvas.setStrokeColor(LINE)
    canvas.line(1.8 * cm, 1.42 * cm, width - 1.8 * cm, 1.42 * cm)
    canvas.setFont("BriefSans", 8.5)
    canvas.setFillColor(MUTED)
    canvas.drawString(1.8 * cm, 0.92 * cm, "Badr Tajini · ECE · Projet d'ingénierie")
    canvas.drawRightString(width - 1.8 * cm, 0.92 * cm, f"Page {doc.page}")
    canvas.restoreState()


def render(source: Path, output: Path) -> None:
    register_fonts()
    # read_text ramène CRLF à LF : même empreinte sous Windows et sous Linux.
    source_hash = hashlib.sha256(source.read_text(encoding="utf-8").encode("utf-8")).hexdigest()
    styles = build_styles()
    width, height = A4
    margin = 1.8 * cm
    top = 1.95 * cm
    bottom = 1.75 * cm
    frame = Frame(margin, bottom, width - 2 * margin, height - top - bottom, id="content", showBoundary=0)
    document = BaseDocTemplate(
        str(output),
        pagesize=A4,
        leftMargin=margin,
        rightMargin=margin,
        topMargin=top,
        bottomMargin=bottom,
        title="Concevoir un outil de red teaming pour les applications LLM",
        author="Badr Tajini",
        subject="ECE - ING5 - Projet d'ingénierie 2026-2027",
        creator="scripts/render_project_brief.py",
        invariant=1,
    )
    document.addPageTemplates(
        [PageTemplate(id="brief", frames=[frame], onPage=lambda canvas, doc: decorate(canvas, doc, source_hash))]
    )
    document.build(parse_markdown(source, styles, width - 2 * margin))


def main() -> int:
    parser = argparse.ArgumentParser(description="Construit le brief PDF depuis PROJECT_BRIEF.md.")
    parser.add_argument("--source", type=Path, default=SOURCE)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    render(args.source.resolve(), args.output.resolve())
    print(args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
