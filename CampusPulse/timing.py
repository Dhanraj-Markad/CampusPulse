"""Is an event upcoming, ongoing or completed? Uses the laptop's clock."""
from datetime import datetime, timedelta

CHECKIN_OPENS = timedelta(hours=1)  # check-in starts this long before the event


def starts(e):
    return datetime.combine(e["event_date"], e["start_time"])


def ends(e):
    return datetime.combine(e["end_date"], e["end_time"])


def status(e):
    now = datetime.now()
    if now < starts(e):
        return "upcoming"
    return "ongoing" if now <= ends(e) else "completed"


EXIT_OPENS = timedelta(minutes=15)  # exit scan starts this long before the end
EXIT_CLOSES = timedelta(hours=1)    # and stops this long after the end


def exit_window(e):
    return max(starts(e), ends(e) - EXIT_OPENS), ends(e) + EXIT_CLOSES


def completion_ready(r):
    """Completion certificate: came, event over, and scanned out if the event needs it."""
    return bool(r["checkin_time"]) and status(r) == "completed" and (not r["need_exit"] or bool(r["exit_time"]))
