"""Campus Event & Attendance Analytics Dashboard."""
import io
import os
import re
import secrets
from datetime import date, datetime, timedelta
from functools import wraps
from pathlib import Path

import pandas as pd
from plotly.offline import get_plotlyjs
import qrcode
from dotenv import load_dotenv
from werkzeug.security import check_password_hash
from flask import (Flask, abort, flash, jsonify, redirect, render_template, request,
                   send_file, session, url_for)

from certificate import COLLEGE, make_certificate
import accounts
import auto_mail
import mailer
import ml
import timing
from database import db, init_db, new_token
from report import make_report
from roster import COLUMNS, read_roster

BASE = Path(__file__).parent
load_dotenv(BASE / ".env")

DEPARTMENTS = ["Data Science", "Computer Science", "IT", "Animation"]
EVENT_TYPES = ["Workshop", "Seminar", "Hackathon", "Guest Lecture", "Cultural", "Sports"]

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY") or secrets.token_hex(32)
app.config["MAX_CONTENT_LENGTH"] = 2 * 1024 * 1024
app.config.update(SESSION_COOKIE_SAMESITE="Lax", PERMANENT_SESSION_LIFETIME=timedelta(hours=8))


# ---------- security helpers ----------
def csrf_token():
    if "csrf" not in session:
        session["csrf"] = secrets.token_hex(16)
    return session["csrf"]


@app.before_request
def check_csrf():
    if request.method == "POST":
        sent = request.form.get("csrf") or request.headers.get("X-CSRF-Token", "")
        if not secrets.compare_digest(sent.encode(), session.get("csrf", "").encode()) or not sent:
            abort(400, "Your page expired. Go back, refresh and try again.")


@app.before_request
def check_account():
    if session.get("admin") and not session.get("main") and request.endpoint != "static":
        teacher = accounts.find(session.get("user"))
        if not teacher or teacher["password_hash"][-16:] != session.get("stamp"):
            session.clear()


@app.context_processor
def shared():
    return {"csrf_token": csrf_token, "is_admin": session.get("admin", False), "college": COLLEGE, "mail_on": mailer.is_configured(), "is_main": session.get("main", False),
            "user_name": session.get("name", ""),
            "departments": DEPARTMENTS, "event_types": EVENT_TYPES}


def main_only(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if not session.get("main"):
            flash("Only the main admin can manage teachers.", "warning")
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapper


def admin_only(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if not session.get("admin"):
            if request.path.startswith("/api/"):
                return jsonify(status="error", message="Please log in again."), 401
            flash("Only teachers can open this page. Please log in.", "warning")
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapper


EVENT_LIST = """
SELECT e.*, COUNT(r.reg_id) AS registered, COUNT(a.attendance_id) AS attended
FROM events e
LEFT JOIN registrations r ON r.event_id = e.event_id
LEFT JOIN attendance a ON a.reg_id = r.reg_id
{where}
GROUP BY e.event_id ORDER BY e.event_date, e.start_time
"""

FULL_RECORD = """
SELECT r.reg_id, r.qr_token, r.registered_at, s.roll_no, s.full_name, s.email, s.department,
       s.semester, e.event_id, e.title, e.event_type, e.event_date, e.start_time, e.venue,
       e.end_date, e.end_time, a.checkin_time, a.exit_time, e.need_exit, a.certificate_code, a.scanned_by, f.rating, f.comments
FROM registrations r
JOIN students s ON s.student_id = r.student_id
JOIN events e ON e.event_id = r.event_id
LEFT JOIN attendance a ON a.reg_id = r.reg_id
LEFT JOIN feedback f ON f.reg_id = r.reg_id
"""


def with_status(rows):
    for row in rows:
        row["status"] = timing.status(row)
    return rows


def one_record(cur, column, value):
    cur.execute(FULL_RECORD + f" WHERE {column} = %s", (value,))
    return cur.fetchone()


# ---------- public pages ----------
@app.route("/")
def home():
    with db() as cur:
        cur.execute(EVENT_LIST.format(where=""))
        events = with_status(cur.fetchall())
        cur.execute("SELECT (SELECT COUNT(*) FROM events) AS events,"
                    " (SELECT COUNT(*) FROM registrations) AS registrations,"
                    " (SELECT COUNT(*) FROM attendance) AS attended")
        totals = cur.fetchone()
    groups = {k: [e for e in events if e["status"] == k] for k in ("ongoing", "upcoming", "completed")}
    groups["completed"].reverse()  # newest first
    return render_template("home.html", groups=groups, totals=totals)


@app.route("/event/<int:event_id>", methods=["GET", "POST"])
def event_page(event_id):
    with db() as cur:
        # FOR UPDATE: two students cannot take the last seat at the same moment
        lock = " FOR UPDATE" if request.method == "POST" else ""
        cur.execute("SELECT * FROM events WHERE event_id = %s" + lock, (event_id,))
        event = cur.fetchone() or abort(404)
        cur.execute("SELECT COUNT(*) AS n FROM registrations WHERE event_id = %s", (event_id,))
        taken = cur.fetchone()["n"]
        seats_left = max(event["max_capacity"] - taken, 0)
        closed = timing.status(event) == "completed"

        if request.method == "POST":
            f = {k: request.form.get(k, "").strip() for k in
                 ("roll_no", "full_name", "email", "department", "semester")}
            f["roll_no"], f["email"] = f["roll_no"].upper(), f["email"].lower()
            cur.execute("SELECT COUNT(*) AS n FROM roster")
            if cur.fetchone()["n"]:  # a college list is uploaded: only those students
                cur.execute("SELECT * FROM roster WHERE roll_no=%s AND email=%s", (f["roll_no"], f["email"]))
                listed = cur.fetchone()
                if not listed:
                    flash("Your roll number and email are not in the college list.", "danger")
                    return redirect(url_for("event_page", event_id=event_id))
                f.update(full_name=listed["full_name"], department=listed["department"],
                         semester=str(listed["semester"]))
            semester = int(f["semester"]) if f["semester"] in [str(n) for n in range(1, 9)] else 0
            if not (f["roll_no"] and f["full_name"] and "@" in f["email"]
                    and f["department"] in DEPARTMENTS and semester):
                flash("Please fill in every field correctly.", "danger")
            elif len(f["roll_no"]) > 30 or len(f["full_name"]) > 120 or len(f["email"]) > 150:
                flash("One of the fields is too long.", "danger")
            else:
                cur.execute("SELECT * FROM students WHERE roll_no = %s", (f["roll_no"],))
                student = cur.fetchone()
                if student and student["email"].lower() != f["email"]:
                    flash("This roll number is registered with a different email.", "danger")
                else:
                    existing = None
                    if student:
                        cur.execute("SELECT 1 FROM registrations WHERE student_id=%s AND event_id=%s",
                                    (student["student_id"], event_id))
                        existing = cur.fetchone()
                    if existing:
                        flash("You are already registered. Use My Passes to open your pass.", "info")
                        return redirect(url_for("my_passes"))
                    own_dept = student["department"] if student else f["department"]
                    if event["dept_only"] and own_dept != event["organizing_dept"]:
                        flash(f"Only {event['organizing_dept']} students can register for this event.", "danger")
                    elif closed or not seats_left:
                        flash("Registration is closed for this event.", "danger")
                    else:
                        if student:
                            student_id = student["student_id"]
                            cur.execute("UPDATE students SET semester=%s WHERE student_id=%s",
                                        (semester, student_id))
                        else:
                            cur.execute(
                                "INSERT INTO students (roll_no, full_name, email, department, semester)"
                                " VALUES (%s,%s,%s,%s,%s) RETURNING student_id",
                                (f["roll_no"], f["full_name"], f["email"], f["department"], semester))
                            student_id = cur.fetchone()["student_id"]
                        token = new_token("EVT", event_id)
                        cur.execute("INSERT INTO registrations (student_id, event_id, qr_token)"
                                    " VALUES (%s,%s,%s)", (student_id, event_id, token))
                        flash("Registration successful. Save your QR pass.", "success")
                        png = io.BytesIO()
                        qrcode.make(token, border=2).save(png, format="PNG")
                        sent = mailer.send_later(
                            f["email"], f"Your entry pass: {event['title']}",
                            f"Hello {f['full_name']},\n\nYou are registered for {event['title']} on "
                            f"{event['event_date']:%d %B %Y} at {event['venue']}.\nShow the attached QR at the door."
                            f"\nPass code: {token}", ("entry_pass.png", png.getvalue(), "image", "png"))
                        if sent:
                            flash("We are also emailing your QR pass.", "info")
                        return redirect(url_for("ticket", token=token))
    return render_template("event.html", e=event, seats_left=seats_left, closed=closed)


@app.route("/my-passes", methods=["GET", "POST"])
def my_passes():
    passes = None
    if request.method == "POST":
        with db() as cur:
            cur.execute(FULL_RECORD + " WHERE s.roll_no = %s AND LOWER(s.email) = %s ORDER BY e.event_date",
                        (request.form.get("roll_no", "").strip().upper(),
                         request.form.get("email", "").strip().lower()))
            passes = cur.fetchall()
    suggestions = []
    if passes:
        liked = [p["event_type"] for p in passes]
        joined = {p["event_id"] for p in passes}
        with db() as cur:
            cur.execute(EVENT_LIST.format(where=""))
            open_events = [e for e in cur.fetchall() if e["event_id"] not in joined
                           and timing.status(e) != "completed"
                           and e["registered"] < e["max_capacity"]
                           and (not e["dept_only"] or e["organizing_dept"] == passes[0]["department"])]
        suggestions = sorted(open_events, key=lambda e: (-liked.count(e["event_type"]),
                             e["organizing_dept"] != passes[0]["department"], e["event_date"]))[:3]
    return render_template("my_passes.html", passes=passes, suggestions=suggestions)


@app.route("/ticket/<token>")
def ticket(token):
    with db() as cur:
        record = one_record(cur, "r.qr_token", token) or abort(404)
    return render_template("ticket.html", t=record, status=timing.status(record), ends=timing.ends(record))


@app.route("/qr/<token>")
def qr_image(token):
    buf = io.BytesIO()
    qrcode.make(token, border=2).save(buf, format="PNG")
    buf.seek(0)
    return send_file(buf, mimetype="image/png")


@app.route("/feedback/<token>", methods=["POST"])
def feedback(token):
    with db() as cur:
        record = one_record(cur, "r.qr_token", token) or abort(404)
        rating = request.form.get("rating", "")
        if record["checkin_time"] and rating in ("1", "2", "3", "4", "5"):
            cur.execute("INSERT INTO feedback (reg_id, rating, comments) VALUES (%s,%s,%s)"
                        " ON CONFLICT (reg_id) DO UPDATE SET rating=EXCLUDED.rating, comments=EXCLUDED.comments",
                        (record["reg_id"], int(rating), request.form.get("comments", "").strip()[:500]))
            flash("Thank you for your feedback.", "success")
    return redirect(url_for("ticket", token=token))


@app.route("/certificate/<token>")
def certificate(token):
    with db() as cur:
        record = one_record(cur, "r.qr_token", token) or abort(404)
    if not record["checkin_time"]:
        flash("The certificate unlocks after check-in.", "warning")
        return redirect(url_for("ticket", token=token))
    kind = "Participation" if request.args.get("kind") == "participation" else "Completion"
    if kind == "Completion" and timing.status(record) != "completed":
        flash("The completion certificate unlocks after the event ends.", "warning")
        return redirect(url_for("ticket", token=token))
    if kind == "Completion" and not timing.completion_ready(record):
        flash("No completion certificate: the exit scan is missing.", "warning")
        return redirect(url_for("ticket", token=token))
    url = url_for("verify", code=record["certificate_code"], _external=True)
    return send_file(make_certificate(record, url, kind), mimetype="application/pdf", as_attachment=True,
                     download_name=f"{kind}_{record['certificate_code']}.pdf")


@app.route("/verify")
@app.route("/verify/<code>")
def verify(code=None):
    code = (code or request.args.get("code", "")).strip().upper()
    record = None
    if code:
        with db() as cur:
            record = one_record(cur, "a.certificate_code", code)
    return render_template("verify.html", code=code, r=record)


# ---------- admin ----------
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        user, error = accounts.login(request.form.get("username", ""), request.form.get("password", ""))
        if user:
            session.clear()
            session.update(user, admin=True)
            session.permanent = False
            return redirect(url_for("dashboard"))
        flash(error, "danger")
    return render_template("login.html", configured=bool(os.getenv("ADMIN_PASSWORD")))


@app.route("/admin/teachers", methods=["GET", "POST"])
@main_only
def teachers():
    if request.method == "POST":
        f = request.form
        action, username = f.get("action"), f.get("username", "").strip().lower()
        password = f.get("password", "")
        if action == "remove":
            with db() as cur:
                cur.execute("DELETE FROM teachers WHERE username=%s", (username,))
                cur.execute("DELETE FROM login_attempts WHERE username=%s", (username,))
            flash("Teacher removed.", "success")
        elif len(password) < 8:
            flash("The password needs at least 8 characters.", "danger")
        elif action == "reset":
            accounts.set_password(username, password)
            flash("Password changed.", "success")
        elif not re.fullmatch(r"[a-z0-9._]{3,50}", username) or not f.get("full_name", "").strip():
            flash("Username: 3 or more letters, numbers, dot or underscore.", "danger")
        elif username == accounts.main_admin() or not accounts.add(username, f["full_name"].strip()[:80], password):
            flash("That username is already used.", "danger")
        else:
            flash("Teacher added.", "success")
        return redirect(url_for("teachers"))
    with db() as cur:
        cur.execute("SELECT username, full_name FROM teachers ORDER BY full_name")
        rows = cur.fetchall()
    return render_template("teachers.html", teachers=rows)


@app.route("/admin/password", methods=["GET", "POST"])
@admin_only
def change_password():
    if session.get("main"):
        flash("Change the main admin password in the .env file.", "info")
        return redirect(url_for("teachers"))
    if request.method == "POST":
        teacher = accounts.find(session["user"])
        new = request.form.get("new", "")
        if not check_password_hash(teacher["password_hash"], request.form.get("old", "")):
            flash("The old password is wrong.", "danger")
        elif len(new) < 8:
            flash("The new password needs at least 8 characters.", "danger")
        else:
            accounts.set_password(session["user"], new)
            session.clear()
            flash("Password changed. Please log in again.", "success")
            return redirect(url_for("login"))
    return render_template("password.html")


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return redirect(url_for("home"))


@app.route("/admin/events", methods=["GET", "POST"])
@app.route("/admin/events/<int:event_id>", methods=["GET", "POST"])
@admin_only
def manage_events(event_id=None):
    with db() as cur:
        if request.method == "POST":
            f = request.form
            try:
                values = (f["title"].strip()[:180], f["event_type"], f["organizing_dept"],
                          date.fromisoformat(f["event_date"]),
                          datetime.strptime(f["start_time"][:5], "%H:%M").time(),
                          f["venue"].strip()[:120], int(f["max_capacity"]), f.get("description", "").strip()[:500], bool(f.get("dept_only")),
                          date.fromisoformat(f["end_date"]),
                          datetime.strptime(f["end_time"][:5], "%H:%M").time(),
                          bool(f.get("need_exit")))
                if datetime.combine(values[9], values[10]) <= datetime.combine(values[3], values[4]):
                    flash("The end must be after the start.", "danger")
                    return redirect(request.path)
                if not (values[0] and values[5] and values[6] > 0
                        and values[1] in EVENT_TYPES and values[2] in DEPARTMENTS):
                    raise ValueError
            except (KeyError, ValueError):
                flash("Please check the event details.", "danger")
                return redirect(request.path)
            if event_id:
                cur.execute("UPDATE events SET title=%s, event_type=%s, organizing_dept=%s, event_date=%s,"
                            " start_time=%s, venue=%s, max_capacity=%s, description=%s, dept_only=%s, end_date=%s, end_time=%s, need_exit=%s WHERE event_id=%s",
                            values + (event_id,))
            else:
                cur.execute("INSERT INTO events (title, event_type, organizing_dept, event_date, start_time,"
                            " venue, max_capacity, description, dept_only, end_date, end_time, need_exit)"
                            " VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)", values)
            flash("Event saved.", "success")
            return redirect(url_for("manage_events"))
        editing = None
        if event_id:
            cur.execute("SELECT * FROM events WHERE event_id=%s", (event_id,))
            editing = cur.fetchone() or abort(404)
        cur.execute(EVENT_LIST.format(where=""))
        events = with_status(cur.fetchall())
    return render_template("manage.html", events=events, editing=editing)


@app.route("/admin/events/<int:event_id>/delete", methods=["POST"])
@admin_only
def delete_event(event_id):
    with db() as cur:
        cur.execute("DELETE FROM events WHERE event_id=%s", (event_id,))
    flash("Event deleted.", "success")
    return redirect(url_for("manage_events"))


@app.route("/admin/registrations/<int:reg_id>/delete", methods=["POST"])
@admin_only
def delete_registration(reg_id):
    with db() as cur:
        cur.execute("DELETE FROM registrations WHERE reg_id=%s RETURNING student_id", (reg_id,))
        row = cur.fetchone()
        if row:  # also forget the student if no other registration is left
            cur.execute("DELETE FROM students s WHERE s.student_id=%s AND NOT EXISTS"
                        " (SELECT 1 FROM registrations r WHERE r.student_id=s.student_id)", (row["student_id"],))
            flash("Student removed from the event.", "success")
    return redirect(url_for("records"))


@app.route("/admin/events/<int:event_id>/certificates", methods=["POST"])
@admin_only
def email_certificates(event_id):
    with db() as cur:
        cur.execute(FULL_RECORD + " WHERE e.event_id=%s AND a.checkin_time IS NOT NULL", (event_id,))
        rows = [r for r in cur.fetchall() if timing.completion_ready(r)]
    if not mailer.is_configured():
        flash("Email is not set up yet.", "warning")
    elif not rows:
        flash("No student is ready yet. The event must end, and exit scan must be done if required.", "warning")
    else:
        messages = []
        for r in rows:
            pdf = make_certificate(r, url_for("verify", code=r["certificate_code"], _external=True))
            messages.append((r["email"], f"Your completion certificate: {r['title']}",
                             f"Hello {r['full_name']},\n\nYou completed {r['title']}. Your certificate is attached.",
                             ("certificate.pdf", pdf.getvalue(), "application", "pdf")))
        mailer.send_many(messages)
        with db() as cur:
            cur.execute("UPDATE attendance SET completion_sent=TRUE WHERE reg_id = ANY(%s)",
                        ([r["reg_id"] for r in rows],))
        flash(f"Sending {len(messages)} certificates.", "success")
    return redirect(url_for("manage_events"))


@app.route("/scanner")
@admin_only
def scanner():
    with db() as cur:
        cur.execute(EVENT_LIST.format(where=""))
        events = cur.fetchall()
    return render_template("scanner.html", events=events)


@app.route("/scanner/door")
@admin_only
def door():
    with db() as cur:
        cur.execute(EVENT_LIST.format(where=""))
        events = [e for e in cur.fetchall() if datetime.now() <= timing.exit_window(e)[1]]
    return render_template("door.html", events=events)


def check_out(cur, record):
    """Exit scan: only near the end, so a student who leaves early cannot use it."""
    who = f"{record['full_name']} ({record['roll_no']})"
    opens, closes = timing.exit_window(record)
    if not record["checkin_time"]:
        return jsonify(status="error", message=f"{who} did not scan at entry."), 409
    if datetime.now() < opens:
        return jsonify(status="error", message=f"Too early. Exit scan opens at {opens:%d %b, %I:%M %p}."), 409
    if datetime.now() > closes:
        return jsonify(status="error", message="Exit scan is closed for this event."), 409
    cur.execute("UPDATE attendance SET exit_time=%s WHERE reg_id=%s AND exit_time IS NULL",
                (datetime.now(), record["reg_id"]))
    fresh = cur.rowcount == 1
    return jsonify(status="success" if fresh else "warning",
                   message=f"{who} checked out." if fresh else f"{who} already checked out.",
                   event=record["title"])


def checked_by(volunteer):
    volunteer, name = str(volunteer or "").strip(), session["name"]
    return name if volunteer in ("", name) else f"{volunteer[:40]} (login: {name})"


@app.route("/api/checkin", methods=["POST"])
@admin_only
def checkin():
    data = request.get_json(silent=True) or {}
    token = str(data.get("qr_token", "")).strip().upper()
    event_id = str(data.get("event_id", ""))
    with db() as cur:
        record = one_record(cur, "r.qr_token", token)
        if not record:
            return jsonify(status="error", message="Invalid QR pass."), 404
        if event_id and event_id != str(record["event_id"]):
            return jsonify(status="error", message=f"This pass is for another event: {record['title']}"), 409
        if data.get("mode") == "exit":
            return check_out(cur, record)
        if datetime.now() < timing.starts(record) - timing.CHECKIN_OPENS:
            return jsonify(status="error", message="Check-in opens 1 hour before the event starts."), 409
        if timing.status(record) == "completed":
            return jsonify(status="error", message="This event has ended. Check-in is closed."), 409
        cur.execute("INSERT INTO attendance (reg_id, checkin_time, scanned_by, certificate_code)"
                    " VALUES (%s,%s,%s,%s) ON CONFLICT (reg_id) DO NOTHING",
                    (record["reg_id"], datetime.now(),
                     checked_by(data.get("scanned_by"))[:100],
                     new_token("CERT", record["event_id"])))
        fresh = cur.rowcount == 1
    if fresh:
        with db() as cur:
            cur.execute("UPDATE attendance SET site_url=%s WHERE reg_id=%s", (request.url_root, record["reg_id"]))
            done = one_record(cur, "r.qr_token", token)
        if mailer.is_configured():
            pdf = make_certificate(done, url_for("verify", code=done["certificate_code"], _external=True),
                                   "Participation")
            mailer.send_later(done["email"], f"Your participation certificate: {done['title']}",
                              f"Hello {done['full_name']},\n\nYour attendance is recorded. Your participation "
                              "certificate is attached.\nThe completion certificate comes after the event ends.",
                              ("participation_certificate.pdf", pdf.getvalue(), "application", "pdf"))
    who = f"{record['full_name']} ({record['roll_no']})"
    return jsonify(status="success" if fresh else "warning",
                   message=f"{who} checked in." if fresh else f"{who} was already checked in.",
                   event=record["title"])


def load_frame(cur, event_id=None, department=None):
    where, args = [], []
    if event_id:
        where.append("e.event_id = %s")
        args.append(event_id)
    if department:
        where.append("s.department = %s")
        args.append(department)
    sql = FULL_RECORD + (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY r.reg_id DESC"
    cur.execute(sql, args)
    rows = cur.fetchall()
    df = pd.DataFrame(rows)
    if not df.empty:
        df["present"] = df["checkin_time"].notna().astype(int)
    return rows, df


@app.route("/plotly.js")
def plotly_js():
    response = app.response_class(get_plotlyjs(), mimetype="application/javascript")
    response.cache_control.max_age = 86400
    return response


def predictions(cur):
    """Simple estimate: average past turnout of the same event type."""
    cur.execute(EVENT_LIST.format(where=""))
    events = cur.fetchall()
    past = [e for e in events if timing.status(e) == "completed" and e["registered"]]
    result = []
    for e in events:
        if timing.status(e) == "completed":
            continue
        same = [p for p in past if p["event_type"] == e["event_type"]] or past
        total = sum(p["registered"] for p in same)
        rate = sum(p["attended"] for p in same) / total if total else None
        result.append({"title": e["title"], "registered": e["registered"],
                       "rate": None if rate is None else round(rate * 100),
                       "expected": None if rate is None else round(e["registered"] * rate),
                       "based_on": len(same)})
    return result


def page_data():
    """Every registration and event, ready for the browser."""
    with db() as cur:
        rows, _ = load_frame(cur)
        cur.execute(EVENT_LIST.format(where=""))
        events = cur.fetchall()
    data = [{"reg": r["reg_id"], "roll": r["roll_no"], "name": r["full_name"], "dept": r["department"],
             "sem": r["semester"], "eid": r["event_id"], "title": r["title"], "type": r["event_type"],
             "date": r["event_date"].isoformat(), "day": r["event_date"].strftime("%a"),
             "out": r["exit_time"].strftime("%I:%M %p") if r["exit_time"] else "",
             "present": 1 if r["checkin_time"] else 0, "rating": r["rating"], "by": r["scanned_by"],
             "token": r["qr_token"]} for r in rows]
    open_events = sorted((dict(e, state=timing.status(e)) for e in events if timing.status(e) != "completed"),
                         key=timing.starts)
    events = [{"id": e["event_id"], "title": e["title"], "seats": e["max_capacity"],
               "registered": e["registered"], "attended": e["attended"]} for e in events]
    return {"data": data, "events": events, "open_events": open_events}


@app.route("/dashboard")
@admin_only
def dashboard():
    page = "dashboard.html" if session.get("main") else "teacher_home.html"
    return render_template(page, **page_data())


@app.route("/admin/analytics")
@admin_only
def analytics():
    return render_template("analytics.html", **page_data())


@app.route("/admin/records")
@admin_only
def records():
    return render_template("records.html", **page_data())


@app.route("/admin/insights")
@admin_only
def insights():
    with db() as cur:
        rows, _ = load_frame(cur)
        cur.execute(EVENT_LIST.format(where=""))
        events = cur.fetchall()
    return render_template("insights.html", a=ml.analyse(rows, events))


@app.route("/admin/remind/<int:reg_id>", methods=["POST"])
@admin_only
def remind(reg_id):
    with db() as cur:
        r = one_record(cur, "r.reg_id", reg_id) or abort(404)
    sent = mailer.send_later(r["email"], f"Reminder: {r['title']}",
                             f"Hello {r['full_name']},\n\nReminder: {r['title']} is on {r['event_date']:%d %B %Y}"
                             f" at {r['venue']}. Please bring your QR pass.\nPass code: {r['qr_token']}")
    flash("Reminder is being sent." if sent else "Email is not set up yet.", "success" if sent else "warning")
    return redirect(url_for("insights"))


@app.route("/admin/feedback")
@admin_only
def feedback_board():
    with db() as cur:
        rows, _ = load_frame(cur)
    events, moods = {}, {"Positive": 0, "Neutral": 0, "Negative": 0}
    for r in rows:
        if not r["rating"]:
            continue
        e = events.setdefault(r["event_id"], {"title": r["title"], "ratings": [], "comments": []})
        e["ratings"].append(r["rating"])
        if r["comments"]:
            mood = ml.sentiment(r["comments"])
            moods[mood] += 1
            e["comments"].append({"text": r["comments"], "rating": r["rating"], "mood": mood})
    for e in events.values():
        e["average"] = round(sum(e["ratings"]) / len(e["ratings"]), 1)
        e["stars"] = [e["ratings"].count(n) for n in (5, 4, 3, 2, 1)]
    return render_template("feedback.html", events=sorted(events.values(), key=lambda e: -e["average"]),
                           moods=moods)


@app.route("/admin/leaderboard")
@admin_only
def leaderboard():
    with db() as cur:
        rows, _ = load_frame(cur)
    students, depts = {}, {}
    for r in rows:
        s = students.setdefault(r["roll_no"], {"roll": r["roll_no"], "name": r["full_name"],
                                               "dept": r["department"], "registered": 0, "attended": 0})
        d = depts.setdefault(r["department"], {"dept": r["department"], "registered": 0, "attended": 0})
        for item in (s, d):
            item["registered"] += 1
            item["attended"] += 1 if r["checkin_time"] else 0
    top = sorted((s for s in students.values() if s["attended"]),
                 key=lambda s: (-s["attended"], -s["attended"] / s["registered"], s["roll"]))[:20]
    return render_template("leaderboard.html", top=top,
                           depts=sorted(depts.values(), key=lambda d: -d["attended"]))


@app.route("/admin/students", methods=["GET", "POST"])
@admin_only
def students_list():
    if request.method == "POST":
        if request.form.get("action") == "clear":
            with db() as cur:
                cur.execute("DELETE FROM roster")
            flash("List cleared. Anyone can register again.", "success")
        else:
            file = request.files.get("file")
            try:
                if not file or not file.filename:
                    raise ValueError("Choose a file first.")
                students = read_roster(file, file.filename, DEPARTMENTS)
            except ValueError as error:
                flash(str(error), "danger")
            except Exception:
                flash("Could not read this file.", "danger")
            else:
                with db() as cur:
                    cur.execute("DELETE FROM roster")
                    cur.executemany("INSERT INTO roster VALUES (%s,%s,%s,%s,%s)", students)
                flash(f"{len(students)} students uploaded. Only they can register now.", "success")
        return redirect(url_for("students_list"))
    with db() as cur:
        cur.execute("SELECT * FROM roster ORDER BY roll_no")
        students = cur.fetchall()
    return render_template("students.html", students=students)


@app.route("/admin/students/sample.csv")
@admin_only
def sample_list():
    text = ",".join(COLUMNS) + "\nDS001,Student Name,student@example.com,Data Science,5\n"
    return send_file(io.BytesIO(text.encode()), mimetype="text/csv", as_attachment=True,
                     download_name="student_list_sample.csv")


@app.route("/admin/report/<int:event_id>")
@admin_only
def event_report(event_id):
    with db() as cur:
        cur.execute("SELECT * FROM events WHERE event_id=%s", (event_id,))
        event = cur.fetchone() or abort(404)
        rows, _ = load_frame(cur, event_id)
    return send_file(make_report(event, rows), mimetype="application/pdf", as_attachment=True,
                     download_name=f"Report_event_{event_id}.pdf")


@app.route("/export/<kind>")
@admin_only
def export(kind):
    with db() as cur:
        rows, _ = load_frame(cur, request.args.get("event", type=int),
                             request.args.get("department") or None)
    columns = ["roll_no", "full_name", "email", "department", "semester", "title", "event_type",
               "event_date", "checkin_time", "exit_time", "certificate_code", "rating", "comments", "scanned_by"]
    df = pd.DataFrame(rows, columns=columns)

    def safe(value):  # stop spreadsheet formulas typed by users from running
        return "'" + value if isinstance(value, str) and value[:1] in "=+-@\t\r" and value else value

    for col in df.select_dtypes(include=["object", "string"]).columns:
        df[col] = df[col].map(safe)
    df.insert(8, "status", ["Present" if r["checkin_time"] else "Absent" for r in rows])
    df = df.rename(columns={"scanned_by": "checked_in_by"})
    buf = io.BytesIO()
    if kind == "excel":
        with pd.ExcelWriter(buf, engine="openpyxl") as writer:
            df.to_excel(writer, index=False, sheet_name="Attendance")
            for column in writer.sheets["Attendance"].columns:  # wide columns, so no ########
                longest = max(len(str(cell.value or "")) for cell in column)
                writer.sheets["Attendance"].column_dimensions[column[0].column_letter].width = min(max(longest + 3, 14), 50)
        name, mime = "attendance.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    elif kind == "csv":
        buf.write(df.to_csv(index=False).encode("utf-8-sig"))
        name, mime = "attendance.csv", "text/csv"
    else:
        abort(404)
    buf.seek(0)
    return send_file(buf, mimetype=mime, as_attachment=True, download_name=name)


if __name__ == "__main__":
    init_db()
    auto_mail.start()
    app.run(debug=False, host="127.0.0.1", port=5050)
