"""Every minute: email the completion certificate for events that have ended."""
import threading
import time
from datetime import datetime

import mailer
from certificate import make_certificate
from database import db

DUE = """
UPDATE attendance SET mail_tries = mail_tries + 1, completion_sent = TRUE
WHERE attendance_id IN (
    SELECT a.attendance_id FROM attendance a
    JOIN registrations r ON r.reg_id = a.reg_id
    JOIN events e ON e.event_id = r.event_id
    WHERE NOT a.completion_sent AND a.mail_tries < 3 AND a.site_url IS NOT NULL
      AND e.end_date + e.end_time < %s
      AND (NOT e.need_exit OR a.exit_time IS NOT NULL))
RETURNING attendance_id
"""
DETAILS = """
SELECT a.attendance_id, a.certificate_code, a.site_url, s.roll_no, s.full_name, s.email, s.department,
       s.semester, e.title, e.event_type, e.event_date, e.end_date, e.venue
FROM attendance a JOIN registrations r ON r.reg_id = a.reg_id
JOIN students s ON s.student_id = r.student_id JOIN events e ON e.event_id = r.event_id
WHERE a.attendance_id = ANY(%s)
"""


def send_due():
    if not mailer.is_configured():
        return
    with db() as cur:  # mark first, so the same certificate is never sent twice
        cur.execute(DUE, (datetime.now(),))
        ids = [row["attendance_id"] for row in cur.fetchall()]
        if not ids:
            return
        cur.execute(DETAILS, (ids,))
        rows = cur.fetchall()
    for r in rows:
        try:
            link = f"{r['site_url']}verify/{r['certificate_code']}"
            pdf = make_certificate(r, link, "Completion")
            mailer.send_now(r["email"], f"Your completion certificate: {r['title']}",
                            f"Hello {r['full_name']},\n\nYou completed {r['title']}. Your certificate is attached.",
                            ("completion_certificate.pdf", pdf.getvalue(), "application", "pdf"))
            print("Completion certificate sent to", r["email"])
        except Exception as error:
            print("EMAIL NOT SENT to", r["email"], error)
            with db() as cur:  # try again next minute (3 tries in total)
                cur.execute("UPDATE attendance SET completion_sent = FALSE WHERE attendance_id = %s",
                            (r["attendance_id"],))


def start():
    def loop():
        while True:
            try:
                send_due()
            except Exception as error:
                print("Automatic email problem:", error)
            time.sleep(60)

    threading.Thread(target=loop, daemon=True).start()
