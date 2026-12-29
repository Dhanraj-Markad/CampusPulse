# 🎓 CampusPulse: Campus Event & Attendance Analytics Dashboard

## 📌 Project Overview

CampusPulse is a web application for managing college events. Students register online and get a QR pass, teachers scan the pass at entry and exit, certificates are generated automatically, and dashboards show how students participate.

The project replaces paper attendance sheets and helps the college understand participation across departments, semesters and event types.

## 🛠️ Technologies Used

- **Programming Languages:** Python, JavaScript, HTML, CSS
- **Framework:** Flask
- **Database:** PostgreSQL
- **Libraries:** Pandas, Plotly, scikit-learn, ReportLab, qrcode, openpyxl
- **Email:** Gmail SMTP

## 📊 Key Analysis

- Turnout by event type
- Participation by department
- Participation by semester
- Registered vs present students for each event
- Registration and attendance timeline
- Students who may miss an event
- Students who missed their last two events
- Feedback rating and comment analysis

## 📈 Key Features

- Event creation and online registration
- QR pass for every registration
- Entry and exit scan with full-screen door mode
- Participation and completion certificates (PDF)
- Certificate verification using a unique ID
- Passes and certificates sent by email
- Interactive dashboard with click-to-filter charts
- Student records with search, Excel and CSV export
- Separate admin and teacher logins

## 📂 Project Structure

```text
CampusPulse/
│
├── README.md
├── .env.example
├── .gitignore
└── CampusPulse/
    ├── app.py              # Main application
    ├── database.py         # Database tables
    ├── accounts.py         # Teacher logins
    ├── certificate.py      # Certificate PDF
    ├── mailer.py           # Email sending
    ├── auto_mail.py        # Automatic certificate email
    ├── ml.py               # Attendance estimate and insights
    ├── report.py           # Event report PDF
    ├── roster.py           # Student list upload
    ├── timing.py           # Event timing rules
    ├── requirements.txt
    ├── static/             # CSS and JavaScript
    └── templates/          # Web pages
```

## 🚀 How to Run the Project

### 1. Clone the Repository

```bash
git clone https://github.com/Dhanraj-Markad/CampusPulse.git
```

### 2. Navigate to the Project Folder

```bash
cd CampusPulse/CampusPulse
```

### 3. Install Required Libraries

```bash
pip install -r requirements.txt
```

### 4. Set Up the Database

Create a PostgreSQL database named `campus_events`.

### 5. Add Your Settings

Copy the `.env.example` file into the inner `CampusPulse` folder, rename the copy to `.env`, and fill in your database, admin and email details.

### 6. Run the Application

```bash
python app.py
```

Open http://127.0.0.1:5050 in your browser.

**Note:** The sample records in the application are made-up test data. The attendance estimate runs in practice mode until there is enough real data.

## 🎯 Learning Outcomes

- Learned how a web application works with a database
- Practised basic SQL: tables, constraints and CRUD operations
- Learned to use QR codes for attendance
- Understood data analysis through interactive dashboards
- Got an introduction to Machine Learning

## 👨‍💻 Author

**Dhanraj Markad**

B.Sc. Data Science Student, Deogiri College, Chhatrapati Sambhajinagar

## 📌 Project Type

Final Year Research Project | Data Analytics | Python Web Application
