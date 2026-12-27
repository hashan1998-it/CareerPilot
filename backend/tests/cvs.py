"""Synthetic CVs. Every person, company and contact detail here is invented."""

import io

import docx
import pymupdf
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.pdfgen import canvas
from reportlab.platypus import ListFlowable, Paragraph, SimpleDocTemplate, Spacer

STYLES = getSampleStyleSheet()


def simple_pdf() -> bytes:
    """One column, with bullets that wrap onto a second line."""
    out = io.BytesIO()
    body, heading = STYLES["BodyText"], STYLES["Heading2"]

    def bullets(*texts):
        return ListFlowable([Paragraph(t, body) for t in texts], bulletType="bullet", start="•")

    long_bullet = (
        "Built REST APIs with FastAPI and PostgreSQL that handled bookings for an invented "
        "chain of hotels, and wrote the automated tests that ran before every release."
    )
    story = [
        Paragraph("NIMAL TESTPERSON", STYLES["Title"]),
        Paragraph("Software Engineer", body),
        Paragraph(
            "nimal@example.com | +94 77 000 0000 | linkedin.com/in/nimal-example | Colombo", body
        ),
        Paragraph("Professional Summary", heading),
        Paragraph("Backend engineer who enjoys clear, tested code.", body),
        Paragraph("Work Experience", heading),
        Paragraph("Software Engineer | Example Tech (Pvt) Ltd", body),
        Paragraph("Jan 2023 – Present", body),  # noqa: RUF001
        bullets(long_bullet, "Mentored two interns."),
        Spacer(1, 8),
        Paragraph("Intern - Sample Labs", body),
        Paragraph("06/2022 - 12/2022", body),
        bullets("Fixed defects in a Java application."),
        Paragraph("Education", heading),
        Paragraph("BSc (Hons) in Information Technology", body),
        Paragraph("University of Examples, 2018 - 2022", body),
        Paragraph("Technical Skills", heading),
        Paragraph("Languages: Python, Java, SQL", body),
        Paragraph("Cloud: AWS (EC2, S3), Docker", body),
        Paragraph("Languages", heading),
        Paragraph("English, Sinhala", body),
        Paragraph("References", heading),
        Paragraph("Dr. Kamala Sample, +94 71 111 1111, kamala@example.org", body),
    ]
    SimpleDocTemplate(out, pagesize=A4).build(story)
    return out.getvalue()


def two_column_pdf() -> bytes:
    """A sidebar with contact details and skills next to the main column."""
    out = io.BytesIO()
    pdf = canvas.Canvas(out, pagesize=A4)

    def column(x, lines):
        y = 780
        for text in lines:
            if text:
                pdf.drawString(x, y, text)
            y -= 16 if text else 24

    column(40, ["Contact", "sithara@example.com", "077 000 0001", "", "Skills", "Figma", "HTML"])
    column(
        230,
        [
            "Sithara Example", "", "Experience", "UI Designer", "Imaginary Studio", "2021 - 2024",
            "Designed screens for a fictional shop.", "", "Education", "Diploma in Design",
            "Sample Institute", "2020",
        ],
    )  # fmt: skip
    pdf.save()
    return out.getvalue()


def scanned_pdf() -> bytes:
    out = io.BytesIO()
    pdf = canvas.Canvas(out, pagesize=A4)
    pdf.rect(100, 100, 300, 500, fill=1)
    pdf.save()
    return out.getvalue()


def locked_pdf() -> bytes:
    out = io.BytesIO()
    pdf = canvas.Canvas(out, pagesize=A4, encrypt="synthetic-password")
    pdf.drawString(100, 700, "Private text")
    pdf.save()
    return out.getvalue()


def long_pdf(pages: int) -> bytes:
    out = io.BytesIO()
    pdf = canvas.Canvas(out, pagesize=A4)
    for _ in range(pages):
        pdf.drawString(100, 700, "Synthetic page of text")
        pdf.showPage()
    pdf.save()
    return out.getvalue()


def _save(document) -> bytes:
    out = io.BytesIO()
    document.save(out)
    return out.getvalue()


def table_docx() -> bytes:
    """Contact details in the page header, jobs in a table, and a name in a text box."""
    document = docx.Document()
    document.sections[0].header.paragraphs[0].text = "ruwan@example.com  |  (011) 200-0000"
    host = document.add_paragraph()
    host._p.append(
        parse_xml(
            f'<w:r {nsdecls("w")} xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006">'
            '<mc:AlternateContent><mc:Choice Requires="wps"><w:txbxContent><w:p><w:r>'
            "<w:t>Ruwan Sample-Perera</w:t></w:r></w:p></w:txbxContent></mc:Choice>"
            "<mc:Fallback><w:txbxContent><w:p><w:r><w:t>Ruwan Sample-Perera</w:t></w:r></w:p>"
            "</w:txbxContent></mc:Fallback></mc:AlternateContent></w:r>"
        )
    )
    document.add_heading("EMPLOYMENT HISTORY", 1)
    table = document.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "2020 - 2024"
    table.cell(0, 1).text = "Accountant\nSample Holdings PLC"
    table.cell(0, 1).add_paragraph("Prepared monthly accounts.", style="List Bullet")
    table.cell(1, 0).text = "March 2018 to February 2020"
    table.cell(1, 1).text = "Accounts Assistant\nExample Traders"
    document.add_heading("Qualifications", 1)
    document.add_paragraph("G.C.E. Advanced Level, Example College, 2017")
    document.add_heading("Certifications", 1)
    document.add_paragraph("Synthetic Accounting Certificate, Level 2", style="List Bullet")
    document.add_heading("Hobbies", 1)
    document.add_paragraph("Chess")
    return _save(document)


def text_docx(text: str) -> bytes:
    document = docx.Document()
    for line in text.splitlines():
        document.add_paragraph(line)
    return _save(document)


def photo() -> bytes:
    """A plain picture instead of a person."""
    pixmap = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 300, 200))
    pixmap.set_rect(pixmap.irect, (120, 150, 200))
    return pixmap.tobytes("png")
