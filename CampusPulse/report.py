"""One-page PDF report for an event."""
import io
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from certificate import COLLEGE, DEPARTMENT


def make_report(event, rows):
    styles = getSampleStyleSheet()
    present = [r for r in rows if r["checkin_time"]]
    ratings = [r["rating"] for r in rows if r["rating"]]
    story = [Paragraph(escape(COLLEGE), styles["Title"]), Paragraph(escape(DEPARTMENT), styles["Normal"]),
             Spacer(1, 14), Paragraph("Event report: " + escape(event["title"]), styles["Heading2"]),
             Paragraph(escape(f"{event['event_type']} | {event['event_date']:%d %B %Y} | {event['venue']}"),
                       styles["Normal"]), Spacer(1, 12)]

    def table(data):
        t = Table(data, hAlign="LEFT", repeatRows=1)
        t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                               ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e0e7ff")),
                               ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold")]))
        return t

    turnout = f"{len(present) * 100 / len(rows):.1f}%" if rows else "-"
    rating = f"{sum(ratings) / len(ratings):.1f} / 5 ({len(ratings)})" if ratings else "-"
    story += [table([["Seats", "Registered", "Attended", "Turnout", "Rating"],
                     [event["max_capacity"], len(rows), len(present), turnout, rating]]), Spacer(1, 14),
              Paragraph("Department summary", styles["Heading3"])]
    summary = [["Department", "Registered", "Attended"]]
    for d in sorted({r["department"] for r in rows}):
        summary.append([d, sum(r["department"] == d for r in rows), sum(r["department"] == d for r in present)])
    story += [table(summary), Spacer(1, 14), Paragraph("Students who attended", styles["Heading3"])]
    story.append(table([["Roll No", "Name", "Department", "Sem"]] +
                       [[r["roll_no"], Paragraph(escape(r["full_name"]), styles["Normal"]), r["department"],
                         r["semester"]] for r in sorted(present, key=lambda r: r["roll_no"])]))
    comments = [r["comments"] for r in rows if r["comments"]]
    if comments:
        story += [Spacer(1, 14), Paragraph("Feedback comments", styles["Heading3"])]
        story += [Paragraph("- " + escape(c), styles["Normal"]) for c in comments[:25]]
    buf = io.BytesIO()
    SimpleDocTemplate(buf).build(story)
    buf.seek(0)
    return buf
