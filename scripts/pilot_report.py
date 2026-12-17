"""Aggregate pilot usage report from percepta.db without any personal content."""

from collections import defaultdict
import csv
from datetime import timedelta
from pathlib import Path
import sqlite3
import sys

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from core.srs import today_in_tz  # noqa: E402


def generate_pilot_report(db_path: Path | None = None, out_csv: Path | None = None) -> dict:
    db_file = db_path or (BASE_DIR / "percepta.db")
    csv_file = out_csv or (BASE_DIR / "pilot_report.csv")

    conn = sqlite3.connect(str(db_file))
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    users = cur.execute("SELECT id, created_at FROM users").fetchall()
    total_users = len(users)
    signup_dates: dict[int, str] = {}
    signups_per_day: dict[str, int] = defaultdict(int)
    for u in users:
        d = str(u["created_at"] or "")[:10]
        if d:
            signup_dates[u["id"]] = d
            signups_per_day[d] += 1

    events = cur.execute("SELECT user_id, type, created_at FROM usage_events").fetchall()
    dau_sets: dict[str, set[int]] = defaultdict(set)
    user_active_days: dict[int, set[str]] = defaultdict(set)
    feature_counts: dict[str, int] = defaultdict(int)
    cards_reviewed_by_user: dict[int, int] = defaultdict(int)

    for ev in events:
        uid = ev["user_id"]
        etype = ev["type"]
        day = str(ev["created_at"] or "")[:10]
        feature_counts[etype] += 1
        if day:
            dau_sets[day].add(uid)
            user_active_days[uid].add(day)
        if etype == "card_reviewed":
            cards_reviewed_by_user[uid] += 1

    # Day-1 and Day-7 return rates
    from datetime import date

    d1_eligible = d1_returned = d7_eligible = d7_returned = 0
    today = today_in_tz("Asia/Kolkata")
    for uid, sday in signup_dates.items():
        try:
            sd = date.fromisoformat(sday)
        except ValueError:
            continue
        if (today - sd).days >= 1:
            d1_eligible += 1
            if (sd + timedelta(days=1)).isoformat() in user_active_days.get(uid, set()):
                d1_returned += 1
        if (today - sd).days >= 7:
            d7_eligible += 1
            if (sd + timedelta(days=7)).isoformat() in user_active_days.get(uid, set()):
                d7_returned += 1

    day1_rate = round((d1_returned / d1_eligible) * 100, 1) if d1_eligible else 0.0
    day7_rate = round((d7_returned / d7_eligible) * 100, 1) if d7_eligible else 0.0

    active_users = len(user_active_days)
    avg_cards = round(sum(cards_reviewed_by_user.values()) / active_users, 2) if active_users else 0.0

    # Average streak across users with review logs
    logs = cur.execute("SELECT user_id, reviewed_at FROM review_log").fetchall()
    review_days: dict[int, set[date]] = defaultdict(set)
    for lg in logs:
        try:
            review_days[lg["user_id"]].add(date.fromisoformat(str(lg["reviewed_at"])[:10]))
        except ValueError:
            pass
    streaks = []
    for uid, days in review_days.items():
        cursor = today if today in days else (today - timedelta(days=1))
        st = 0
        while cursor in days:
            st += 1
            cursor -= timedelta(days=1)
        streaks.append(st)
    avg_streak = round(sum(streaks) / len(streaks), 2) if streaks else 0.0
    conn.close()

    rows = [
        ("total_users", total_users),
        ("day1_return_rate_pct", day1_rate),
        ("day7_return_rate_pct", day7_rate),
        ("avg_cards_reviewed_per_active_user", avg_cards),
        ("avg_streak_days", avg_streak),
    ]
    for day, cnt in sorted(signups_per_day.items()):
        rows.append((f"signups_{day}", cnt))
    for day, uids in sorted(dau_sets.items()):
        rows.append((f"dau_{day}", len(uids)))
    for ftype, cnt in sorted(feature_counts.items()):
        rows.append((f"feature_{ftype}", cnt))

    with open(csv_file, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["metric", "value"])
        writer.writerows(rows)

    for k, v in rows:
        print(f"{k}: {v}")
    return dict(rows)


if __name__ == "__main__":
    generate_pilot_report()
