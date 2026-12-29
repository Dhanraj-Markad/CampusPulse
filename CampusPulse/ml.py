"""Predicts who may miss an event, finds patterns in past attendance, reads comment mood."""
import random

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

import timing

CATEGORY = ["department", "event_type", "weekday"]
NUMBER = ["semester", "hour", "past_rate", "past_count"]


def features(rows):
    """One line per registration. 'past' values use only EARLIER finished events (no cheating)."""
    history, lines = {}, []
    ordered = sorted(rows, key=lambda r: (r["event_date"], r["event_id"]))
    pending = []  # results of the current day, added only after that day
    current = None
    for r in ordered:
        if r["event_date"] != current:
            for roll, came in pending:
                history.setdefault(roll, []).append(came)
            pending, current = [], r["event_date"]
        past = history.get(r["roll_no"], [])
        came = int(r["checkin_time"] is not None)
        finished = timing.status(r) == "completed"
        lines.append({"reg_id": r["reg_id"], "event_id": r["event_id"], "roll_no": r["roll_no"],
                      "name": r["full_name"], "email": r["email"], "title": r["title"],
                      "department": r["department"], "event_type": r["event_type"],
                      "weekday": r["event_date"].strftime("%a"), "semester": r["semester"],
                      "date": r["event_date"], "hour": r["start_time"].hour, "past_rate": float(np.mean(past)) if past else 0.5,
                      "past_count": len(past), "came": came, "finished": finished,
                      "upcoming": not finished and not came})
        if finished:
            pending.append((r["roll_no"], came))
    return pd.DataFrame(lines)


def demo_data(n=600):
    """Invented practice data, used only when there is not enough real data."""
    random.seed(7)
    lines = []
    for i in range(n):
        kind = random.choice(["Workshop", "Seminar", "Hackathon", "Cultural", "Guest Lecture"])
        semester, past_count = random.randint(1, 8), random.randint(0, 6)
        past_rate = random.random() if past_count else 0.5
        hour = random.choice([9, 10, 11, 14, 16])
        chance = 0.25 + 0.55 * past_rate + (0.15 if kind in ("Workshop", "Hackathon") else 0) - (0.2 if semester >= 7 else 0) - (0.1 if hour >= 16 else 0)
        lines.append({"event_id": i % 20, "department": random.choice(["Data Science", "Computer Science", "IT", "Animation"]),
                      "event_type": kind, "weekday": random.choice(["Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]),
                      "semester": semester, "hour": hour, "past_rate": past_rate, "past_count": past_count,
                      "came": int(random.random() < chance)})
    return pd.DataFrame(lines)


def pipeline(model):
    prep = ColumnTransformer([("cat", OneHotEncoder(handle_unknown="ignore"), CATEGORY),
                              ("num", StandardScaler(), NUMBER)])
    return make_pipeline(prep, model)


def reason(past_count, past_rate):
    if not past_count:
        return "No earlier events"
    return f"Came to {int(round(past_rate * past_count))} of {past_count} earlier"


def patterns(real):
    """Best and weakest group for each question, using only finished events."""
    if not len(real):
        return []
    slot = real.hour.map(lambda h: "Morning" if h < 12 else "Afternoon" if h < 16 else "Evening")
    questions = [("Event type", real.event_type), ("Day", real.weekday), ("Start time", slot),
                 ("Department", real.department)]
    result = []
    for label, column in questions:
        g = real.groupby(column).came.agg(["mean", "sum", "size"])
        g = g[g["size"] >= 5].sort_values("mean", ascending=False)  # ignore tiny groups
        if len(g) < 2 or g["mean"].iloc[0] == g["mean"].iloc[-1]:
            continue
        items = [{"name": str(name), "rate": int(round(r["mean"] * 100)), "came": int(r["sum"]),
                  "total": int(r["size"])} for name, r in g.iterrows()]
        result.append({"label": label, "items": items, "best": items[0], "worst": items[-1]})
    return result


def follow_up(real):
    """Students who missed their last two finished events."""
    people = []
    if not len(real):
        return people
    for roll, g in real.groupby("roll_no", sort=False):
        g = g.sort_values(["date", "event_id"])
        last = g.tail(2)
        if len(last) == 2 and last.came.sum() == 0:
            people.append({"name": last["name"].iloc[-1], "roll_no": roll,
                           "department": last.department.iloc[-1], "missed": ", ".join(last.title)})
    return people


def analyse(rows, events):
    df = features(rows)
    real = df[df.finished] if len(df) else df
    enough = len(real) >= 60 and real.came.value_counts().min() >= 10 and real.event_id.nunique() >= 3
    train = real if enough else demo_data()
    model = pipeline(LogisticRegression(max_iter=1000)).fit(train[CATEGORY + NUMBER], train.came)

    people, chances = [], {}
    upcoming = df[df.upcoming] if len(df) else df
    if len(upcoming):
        upcoming = upcoming.assign(chance=model.predict_proba(upcoming[CATEGORY + NUMBER])[:, 1])
        chances = upcoming.groupby("event_id").chance.sum().to_dict()
        for r in upcoming.sort_values("chance").head(15).itertuples():
            people.append({"reg_id": r.reg_id, "name": r.name, "roll_no": r.roll_no, "title": r.title,
                           "chance": int(round(r.chance * 100)), "why": reason(r.past_count, r.past_rate)})

    cards = []
    for e in sorted(events, key=lambda e: timing.starts(e)):
        state = timing.status(e)
        if state == "completed":
            continue
        filled = int(round(100 * e["registered"] / e["max_capacity"])) if e["max_capacity"] else 0
        if filled >= 90:
            tip = "Almost full. Arrange seats and an extra volunteer."
        elif filled < 40:
            tip = "Few registrations. Share the event link again."
        else:
            tip = "Registrations are going well."
        cards.append({"title": e["title"], "state": state, "date": e["event_date"], "filled": filled,
                      "registered": e["registered"], "seats": e["max_capacity"], "tip": tip,
                      "expected": int(round(e["attended"] + chances.get(e["event_id"], 0)))})
    return {"demo": not enough, "real_rows": len(real), "people": people, "cards": cards,
            "patterns": patterns(real), "follow_up": follow_up(real),
            "sample": bool(len(real)) and bool(real.roll_no.str.startswith("SAMPLE").any())}


GOOD = ["very good event", "excellent session", "loved it", "really helpful workshop", "great speaker", "learned a lot",
        "amazing experience", "well organised", "very useful and informative", "nice and interesting", "awesome hackathon",
        "good explanation", "enjoyed the program", "fantastic", "best event of the year", "clear and easy to understand"]
BAD = ["very bad event", "boring session", "waste of time", "not useful", "poor management", "could not hear anything",
       "too long and confusing", "not organised", "worst experience", "speaker was not good", "did not learn anything",
       "disappointing", "started very late", "bad sound system", "too crowded and uncomfortable", "not good"]
OKAY = ["it was okay", "average event", "fine", "normal session", "nothing special", "it was alright", "okay but could improve",
        "medium level", "some parts were fine", "decent", "ordinary program", "neither good nor bad"]

_sentiment = None


def sentiment(text):
    """Small text classifier: English only, trained on the example sentences above."""
    global _sentiment
    if _sentiment is None:
        _sentiment = make_pipeline(TfidfVectorizer(ngram_range=(1, 2)), LogisticRegression(C=10, max_iter=1000))
        _sentiment.fit(GOOD + BAD + OKAY, ["Positive"] * len(GOOD) + ["Negative"] * len(BAD) + ["Neutral"] * len(OKAY))
    if not _sentiment[0].transform([text]).nnz:
        return "Neutral"
    return str(_sentiment.predict([text])[0])
