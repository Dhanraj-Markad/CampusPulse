# CampusPulse: Campus Event & Attendance Analytics Dashboard

A web application for college events. Students register and get a QR pass, teachers scan it at entry and exit,
certificates are created automatically, and dashboards show participation.

## Features
- Event registration with a QR pass
- Entry and exit scan, with a full-screen door mode
- Participation and completion certificates (PDF) with verification
- Email of passes and certificates
- Interactive dashboard, student records, Excel and CSV export
- Attendance estimate using Logistic Regression
- Separate admin and teacher logins

## Built with
Python, Flask, PostgreSQL, Pandas, Plotly, scikit-learn, ReportLab, HTML, CSS, JavaScript

## Run
1. Install PostgreSQL and create a database named `campus_events`.
2. Copy `.env.example` to `.env` and fill in your settings.
3. `pip install -r requirements.txt`
4. `python app.py`, then open http://127.0.0.1:5050

The sample records in the app are made-up test data.
