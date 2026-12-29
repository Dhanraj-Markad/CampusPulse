"""Draws the PDF certificate."""
import io

import qrcode
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas

COLLEGE = "Deogiri College, Chhatrapati Sambhajinagar"
DEPARTMENT = "Department of Computer Science, IT & Animation"


def make_certificate(record, verify_url, kind="Completion"):
    buf = io.BytesIO()
    width, height = landscape(A4)
    c = canvas.Canvas(buf, pagesize=(width, height))

    def line(text, y, font, size, color):
        while stringWidth(text, font, size) > width - 130 and size > 8:
            size -= 1
        c.setFont(font, size)
        c.setFillColor(colors.HexColor(color))
        c.drawCentredString(width / 2, y, text)

    c.setFillColor(colors.HexColor("#fffdf7"))
    c.rect(0, 0, width, height, fill=1, stroke=0)
    c.setStrokeColor(colors.HexColor("#312e81"))
    c.setLineWidth(10)
    c.rect(24, 24, width - 48, height - 48)
    c.setStrokeColor(colors.HexColor("#d97706"))
    c.setLineWidth(1.5)
    c.rect(40, 40, width - 80, height - 80)

    line(COLLEGE.upper(), height - 92, "Helvetica-Bold", 21, "#312e81")
    line(DEPARTMENT, height - 114, "Helvetica", 12, "#475569")
    line(f"Certificate of {kind}", height - 175, "Times-Bold", 36, "#b45309")
    line("This is to certify that", height - 222, "Helvetica", 14, "#334155")
    line(record["full_name"], height - 265, "Times-BoldItalic", 32, "#0f172a")
    line(f"Roll No: {record['roll_no']}  |  {record['department']}  |  Semester {record['semester']}",
         height - 290, "Helvetica", 12, "#475569")
    action = "has successfully completed" if kind == "Completion" else "participated in"
    line(f"{action} the {record['event_type']}", height - 328, "Helvetica", 14, "#334155")
    line(record["title"], height - 360, "Helvetica-Bold", 21, "#312e81")
    when = f"on {record['event_date']:%d %B %Y}"
    if record["end_date"] != record["event_date"]:
        when = f"from {record['event_date']:%d %B %Y} to {record['end_date']:%d %B %Y}"
    line(f"held {when} at {record['venue']}.",
         height - 386, "Helvetica", 12, "#475569")

    c.setStrokeColor(colors.HexColor("#64748b"))
    c.line(100, 112, 270, 112)
    c.line(width - 270, 112, width - 100, 112)
    c.setFillColor(colors.HexColor("#1e293b"))
    c.setFont("Helvetica-Bold", 11)
    c.drawCentredString(185, 96, "Event Coordinator")
    c.drawCentredString(width - 185, 96, "Head of Department")

    qr = io.BytesIO()
    qrcode.make(verify_url, border=1).save(qr, format="PNG")
    qr.seek(0)
    c.drawImage(ImageReader(qr), width / 2 - 36, 72, 72, 72)
    line(f"Verification ID: {record['certificate_code']}", 56, "Helvetica", 9, "#64748b")

    c.showPage()
    c.save()
    buf.seek(0)
    return buf
