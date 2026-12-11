"""Generate local Word and PDF editions from the academic Markdown report."""

from pathlib import Path
import re
from xml.sax.saxutils import escape

from docx import Document
from docx.shared import Inches, Pt
from PIL import Image
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Image as PDFImage
from reportlab.platypus import PageBreak, Paragraph, Preformatted, SimpleDocTemplate, Spacer

OUTPUT = Path("docs/report")
SOURCE = OUTPUT / "CampusFix.md"
DIAGRAMS = Path("docs/diagrams/rendered")
PARTS = (
    ("factory-method", "Figure 1. Factory Method creators and category products"),
    ("strategy", "Figure 2. Strategy contexts and interchangeable ranking policies"),
    ("observer", "Figure 3. Observer subscription and audit relationships"),
    ("command", "Figure 4. Command invoker, concrete operations, and receiver"),
)


def plain(value):
    value = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", value)
    return value.replace("*", "").replace("`", "").strip()


def add_figures(doc, flow, styles):
    for name, caption in PARTS:
        path = DIAGRAMS / f"{name}.png"
        if not path.exists():
            continue
        with Image.open(path) as image:
            width, height = image.size
        width_in = min(6.4, (2.8 * width / height))
        doc.add_picture(str(path), width=Inches(width_in))
        doc.add_paragraph(caption, "Caption")
        flow.append(PDFImage(str(path), width=width_in * inch, height=width_in * inch * height / width))
        flow.append(Paragraph(caption, styles["Caption"]))


def build():
    doc = Document()
    section = doc.sections[0]
    section.top_margin = section.bottom_margin = section.left_margin = section.right_margin = Inches(1)
    for name, size in (("Normal", 12), ("Title", 19), ("Heading 1", 15), ("Heading 2", 13), ("Caption", 10)):
        style = doc.styles[name]
        style.font.name = "Times New Roman"
        style.font.size = Pt(size)
        style.font.color.rgb = None
        style.paragraph_format.space_after = Pt(6)
    doc.styles["Normal"].paragraph_format.line_spacing = 1.1
    doc.core_properties.title = "CampusFix"
    doc.core_properties.subject = "Software Design Patterns course project"
    styles = getSampleStyleSheet()
    styles["Title"].fontName = "Times-Bold"
    styles.add(ParagraphStyle("Report Body", fontName="Times-Roman", fontSize=12, leading=15, spaceAfter=7))
    styles.add(ParagraphStyle("Report Heading", fontName="Times-Bold", fontSize=15, leading=19,
                              spaceBefore=12, spaceAfter=7, keepWithNext=True))
    styles.add(ParagraphStyle("Caption", fontName="Times-Italic", fontSize=10, leading=12, spaceAfter=9))
    styles.add(ParagraphStyle("Report Code", fontName="Courier", fontSize=8.4, leading=11, spaceAfter=8))
    flow = [Spacer(1, 1.1 * inch)]
    code = None
    in_uml = False
    for line in SOURCE.read_text(encoding="utf-8").splitlines():
        if line.startswith("```"):
            if code is None:
                code = []
            else:
                value = "\n".join(code)
                paragraph = doc.add_paragraph()
                run = paragraph.add_run(value)
                run.font.name = "Courier New"
                run.font.size = Pt(8.5)
                flow.append(Preformatted(value, styles["Report Code"]))
                code = None
            continue
        if code is not None:
            code.append(line)
            continue
        if not line.strip():
            continue
        if line.startswith("# "):
            title = line[2:]
            doc.add_heading(title, 0)
            flow.append(Paragraph(escape(title), styles["Title"]))
        elif line.startswith("## "):
            title = line[3:]
            if title.startswith("1. "):
                doc.add_page_break()
                flow.append(PageBreak())
            if in_uml:
                add_figures(doc, flow, styles)
            in_uml = title.startswith("6. ")
            doc.add_heading(title, 1)
            flow.append(Paragraph(escape(title), styles["Report Heading"]))
        else:
            doc.add_paragraph(plain(line))
            flow.append(Paragraph(escape(plain(line)), styles["Report Body"]))

    def page_number(canvas, document):
        canvas.setTitle("CampusFix")
        canvas.setFont("Times-Roman", 10)
        canvas.setFillColor(colors.HexColor("#41516A"))
        if document.page > 1:
            canvas.drawCentredString(4.25 * inch, .52 * inch, str(document.page))

    doc.save(OUTPUT / "CampusFix-Cpp.docx")
    SimpleDocTemplate(str(OUTPUT / "CampusFix-Cpp.pdf"), rightMargin=inch, leftMargin=inch,
                      topMargin=inch, bottomMargin=inch).build(flow, onFirstPage=page_number, onLaterPages=page_number)


if __name__ == "__main__":
    build()
