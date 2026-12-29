"""Reads the college student list from Excel or CSV."""
import pandas as pd

COLUMNS = ["roll_no", "full_name", "email", "department", "semester"]


def read_roster(file, filename, departments):
    name = filename.lower()
    if not name.endswith((".xlsx", ".csv")):
        raise ValueError("Please upload an .xlsx or .csv file.")
    try:
        if name.endswith(".xlsx"):
            df = pd.read_excel(file, dtype=str)
        else:
            df = pd.read_csv(file, dtype=str, encoding="utf-8-sig")
    except Exception:
        raise ValueError("Could not read this file.")
    df.columns = [str(c).strip().lower().replace(" ", "_") for c in df.columns]
    missing = [c for c in COLUMNS if c not in df.columns]
    if missing:
        raise ValueError("Missing columns: " + ", ".join(missing))
    lookup = {d.lower(): d for d in departments}
    rows = {}
    for line, r in enumerate(df[COLUMNS].fillna("").to_dict("records"), start=2):
        roll = r["roll_no"].strip().upper()
        if not roll:
            continue
        dept = lookup.get(r["department"].strip().lower())
        semester = r["semester"].strip().removesuffix(".0")
        email = r["email"].strip().lower()
        if not (dept and semester in [str(n) for n in range(1, 9)] and "@" in email
                and r["full_name"].strip() and len(roll) <= 30):
            raise ValueError(f"Please check row {line} of your file.")
        rows[roll] = (roll, r["full_name"].strip()[:120], email[:150], dept, int(semester))
    if not rows:
        raise ValueError("The file has no students.")
    return list(rows.values())
