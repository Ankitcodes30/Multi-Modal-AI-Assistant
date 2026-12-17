"""Simplified SM-2 spaced repetition scheduler."""

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo


def today_in_tz(tz_name: str = "Asia/Kolkata") -> date:
    """Return the current calendar date in the user's configured timezone."""
    try:
        tz = ZoneInfo(tz_name or "Asia/Kolkata")
    except Exception:
        tz = ZoneInfo("Asia/Kolkata")
    return datetime.now(tz).date()


def schedule(card_state: dict, grade: int, today: date | None = None) -> dict:
    """Apply simplified SM-2 scheduling for grade 0 (Again), 1 (Hard), 2 (Good), 3 (Easy)."""
    if grade not in (0, 1, 2, 3):
        raise ValueError("Grade must be 0, 1, 2, or 3.")

    base_date = today or today_in_tz()
    ease = float(card_state.get("ease", 2.5) or 2.5)
    interval = int(card_state.get("interval_days", 0) or 0)
    reps = int(card_state.get("repetitions", 0) or 0)

    if grade == 0:  # Again
        reps = 0
        interval = 1
        ease = max(1.3, ease - 0.2)
    elif grade == 1:  # Hard
        interval = max(1, round(interval * 1.2))
        ease = max(1.3, ease - 0.15)
    elif grade == 2:  # Good
        if reps == 0:
            interval = 1
        elif reps == 1:
            interval = 3
        else:
            interval = max(1, round(interval * ease))
        reps += 1
    else:  # Easy (3)
        if reps == 0:
            base = 1
        elif reps == 1:
            base = 3
        else:
            base = max(1, round(interval * ease))
        interval = max(1, round(base * 1.3))
        reps += 1
        ease = ease + 0.15

    return {
        "ease": round(ease, 4),
        "interval_days": interval,
        "repetitions": reps,
        "due_on": base_date + timedelta(days=interval),
    }
