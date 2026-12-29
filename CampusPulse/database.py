"""PostgreSQL connection, tables and sample data."""
import os
import secrets
from contextlib import contextmanager
from datetime import date, datetime, time, timedelta

import psycopg2
from psycopg2.extras import RealDictCursor


@contextmanager
def db():
    """Open a connection, save on success, undo on error, always close."""
    conn = psycopg2.connect(
        host=os.getenv("DB_HOST", "127.0.0.1"),
        port=os.getenv("DB_PORT", "5432"),
        dbname=os.getenv("DB_NAME", "campus_events"),
        user=os.getenv("DB_USER", "postgres"),
        password=os.getenv("DB_PASSWORD", ""),
        cursor_factory=RealDictCursor,
    )
    try:
        with conn, conn.cursor() as cur:
            yield cur
    finally:
        conn.close()


SCHEMA = """
CREATE TABLE IF NOT EXISTS students (
    student_id SERIAL PRIMARY KEY,
    roll_no VARCHAR(30) UNIQUE NOT NULL,
    full_name VARCHAR(120) NOT NULL,
    email VARCHAR(150) NOT NULL,
    department VARCHAR(80) NOT NULL,
    semester INT NOT NULL CHECK (semester BETWEEN 1 AND 8)
);
CREATE TABLE IF NOT EXISTS events (
    event_id SERIAL PRIMARY KEY,
    title VARCHAR(180) NOT NULL,
    event_type VARCHAR(60) NOT NULL,
    organizing_dept VARCHAR(80) NOT NULL,
    event_date DATE NOT NULL,
    venue VARCHAR(120) NOT NULL,
    max_capacity INT DEFAULT 100
);
ALTER TABLE events ADD COLUMN IF NOT EXISTS start_time TIME NOT NULL DEFAULT '10:00';
ALTER TABLE events ADD COLUMN IF NOT EXISTS description TEXT NOT NULL DEFAULT '';
ALTER TABLE events ADD COLUMN IF NOT EXISTS dept_only BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE events ADD COLUMN IF NOT EXISTS end_date DATE;
ALTER TABLE events ADD COLUMN IF NOT EXISTS end_time TIME;
UPDATE events SET end_date = event_date WHERE end_date IS NULL;
UPDATE events SET end_time = CASE WHEN start_time < '17:00' THEN TIME '17:00' ELSE TIME '23:59' END WHERE end_time IS NULL;
CREATE TABLE IF NOT EXISTS registrations (
    reg_id SERIAL PRIMARY KEY,
    student_id INT NOT NULL REFERENCES students(student_id) ON DELETE CASCADE,
    event_id INT NOT NULL REFERENCES events(event_id) ON DELETE CASCADE,
    qr_token VARCHAR(64) UNIQUE NOT NULL,
    registered_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (student_id, event_id)
);
CREATE TABLE IF NOT EXISTS attendance (
    attendance_id SERIAL PRIMARY KEY,
    reg_id INT UNIQUE NOT NULL REFERENCES registrations(reg_id) ON DELETE CASCADE,
    checkin_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    scanned_by VARCHAR(100) DEFAULT 'Event Coordinator',
    certificate_code VARCHAR(64) UNIQUE NOT NULL
);
CREATE TABLE IF NOT EXISTS roster (
    roll_no VARCHAR(30) PRIMARY KEY,
    full_name VARCHAR(120) NOT NULL,
    email VARCHAR(150) NOT NULL,
    department VARCHAR(80) NOT NULL,
    semester INT NOT NULL
);
ALTER TABLE events ADD COLUMN IF NOT EXISTS need_exit BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE attendance ADD COLUMN IF NOT EXISTS exit_time TIMESTAMP;
ALTER TABLE attendance ADD COLUMN IF NOT EXISTS site_url TEXT;
ALTER TABLE attendance ADD COLUMN IF NOT EXISTS completion_sent BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE attendance ADD COLUMN IF NOT EXISTS mail_tries INT NOT NULL DEFAULT 0;
CREATE TABLE IF NOT EXISTS teachers (
    username VARCHAR(50) PRIMARY KEY,
    full_name VARCHAR(80) NOT NULL,
    password_hash TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS login_attempts (
    username VARCHAR(50) PRIMARY KEY,
    failures INT NOT NULL DEFAULT 0,
    locked_until TIMESTAMP
);
CREATE TABLE IF NOT EXISTS feedback (
    reg_id INT PRIMARY KEY REFERENCES registrations(reg_id) ON DELETE CASCADE,
    rating INT NOT NULL CHECK (rating BETWEEN 1 AND 5),
    comments TEXT NOT NULL DEFAULT '',
    submitted_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
"""


FILL_END = """UPDATE events SET end_date = event_date WHERE end_date IS NULL;
UPDATE events SET end_time = CASE WHEN start_time < '17:00' THEN TIME '17:00' ELSE TIME '23:59' END WHERE end_time IS NULL;
"""


def new_token(prefix, event_id):
    return f"{prefix}-{event_id}-{secrets.token_hex(6).upper()}"


def init_db():
    with db() as cur:
        cur.execute(SCHEMA)
        cur.execute("SELECT COUNT(*) AS n FROM events")
        if cur.fetchone()["n"] == 0:
            seed(cur)
            cur.execute(FILL_END)


def seed(cur):
    """Made-up sample data so the charts are not empty. Not real research data."""
    today = date.today()
    events = [
        ("Python & Data Science Bootcamp", "Workshop", "Data Science", 2, time(10), "Computer Lab 1", 80),
        ("Cyber Safety Awareness", "Seminar", "Computer Science", 4, time(11), "Main Auditorium", 150),
        ("Campus AI Hackathon", "Hackathon", "IT", 10, time(9), "Innovation Hall", 100),
        ("3D Animation Showcase", "Cultural", "Animation", 15, time(14), "Seminar Hall B", 120),
    ]
    event_ids = []
    for title, kind, dept, days, start, venue, seats in events:
        cur.execute(
            "INSERT INTO events (title, event_type, organizing_dept, event_date, start_time, venue, max_capacity)"
            " VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING event_id",
            (title, kind, dept, today + timedelta(days=days), start, venue, seats),
        )
        event_ids.append((cur.fetchone()["event_id"], today + timedelta(days=days), start))

    depts = ["Data Science", "Computer Science", "IT", "Animation"]
    students = []
    for i in range(24):
        cur.execute(
            "INSERT INTO students (roll_no, full_name, email, department, semester) VALUES (%s,%s,%s,%s,%s)"
            " ON CONFLICT (roll_no) DO NOTHING RETURNING student_id",
            (f"SAMPLE-{i+1:02d}", f"Sample Student {i+1}", f"sample{i+1}@example.com",
             depts[i % 4], (2, 4, 6)[i % 3]),
        )
        row = cur.fetchone()
        if row:
            students.append(row["student_id"])

    for n, (event_id, day, start) in enumerate(event_ids):
        for k, student_id in enumerate(students):
            if (k + n) % 3 == 0:
                continue
            cur.execute(
                "INSERT INTO registrations (student_id, event_id, qr_token) VALUES (%s,%s,%s) RETURNING reg_id",
                (student_id, event_id, new_token("EVT", event_id)),
            )
            reg_id = cur.fetchone()["reg_id"]
            if (k * 7 + n) % 5 != 0:
                arrived = datetime.combine(day, start) + timedelta(minutes=(k * 3 + n) % 40 - 20)
                cur.execute(
                    "INSERT INTO attendance (reg_id, checkin_time, scanned_by, certificate_code) VALUES (%s,%s,%s,%s)",
                    (reg_id, arrived, "Sample data", new_token("CERT", event_id)),
                )
