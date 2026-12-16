"""Arrival windows on working days (owner rule, 2026-12-07, corrected 2026-12-09).

By 11:30 AM: on time. 11:30 AM to 12:00 PM: late; the first two such arrivals in a
calendar month are free (warning only), from the third the day is a half day.
12:00 PM or later: a half day straight away. The person is warned (Lumina card + WhatsApp) and
Noorish is told. Weekends, public holidays and days covered by approved or
still-pending leave never count; a work-from-home day does. The two founders are
exempt.

Late days are computed live from daily_attendance, never stored, so a corrected
time or a late-approved leave fixes the count by itself. Only the "already told
them" flag is stored (late_notices).
"""
from __future__ import annotations

import logging
from datetime import date, timedelta

from db import get_connection
import leave_store

logger = logging.getLogger(__name__)

LATE_FROM = "11:30:00"                # 11:30-12:00 is late and uses the free allowance
CUTOFF = "12:00:00"                   # 12:00 or later is a half day straight away
ALLOWED_PER_MONTH = 2
START_DATE = "2026-12-08"             # nothing before the rule was announced counts
EXEMPT_IDS = {"emp001", "emp004"}     # Vidit, Kshitij
SHOW_DAYS = 7                         # a card nobody closes stops showing after this
_INACTIVE = {"inactive", "disabled", "left", "removed", "archived", "former"}

_DDL = """CREATE TABLE IF NOT EXISTS late_notices (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    TEXT NOT NULL,
    day        TEXT NOT NULL,
    created_at TEXT DEFAULT (datetime('now')),
    seen_at    TEXT DEFAULT NULL,
    UNIQUE(user_id, day)
)"""


def _db():
    conn = get_connection()
    conn.execute(_DDL)
    return conn


def _people() -> dict:
    from utils import _load_employees
    return {e.get("id"): e for e in _load_employees().get("employees", [])
            if str(e.get("status", "active")).strip().lower() not in _INACTIVE}


def _checkins(user_id: str, month: str) -> dict:
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT date, checkin_time FROM daily_attendance WHERE user_id=? AND date LIKE ? "
            "AND checkin_time IS NOT NULL", (user_id, month + "-%")).fetchall()
    finally:
        conn.close()
    return {r[0]: r[1] for r in rows}


def _leave_windows(user_id: str) -> list:
    conn = get_connection()
    try:
        leave_store._ensure(conn)
        return [(r[0], r[1]) for r in conn.execute(
            "SELECT start_date, end_date FROM employee_leave WHERE user_id=? "
            "AND status IN ('approved','pending') AND COALESCE(leave_type,'full') != 'wfh'",
            (user_id,)).fetchall()]
    finally:
        conn.close()


def _flagged(user_id: str, month: str) -> dict:
    """{day: check-in time} for every counted check-in at 11:30 or later."""
    if user_id in EXEMPT_IDS:
        return {}
    cins = _checkins(user_id, month)
    late = sorted(d for d, cin in cins.items()
                  if d >= START_DATE and cin >= LATE_FROM and date.fromisoformat(d).weekday() < 5)
    if not late:
        return {}
    holidays = leave_store._holiday_dates(late[0], late[-1])
    away = _leave_windows(user_id)
    import hr_edits  # imported here: hr_edits imports leave_store, which imports this module lazily
    pardoned = hr_edits.marked_days(user_id, "office_work", "excuse_late")
    return {d: cins[d] for d in late
            if d not in holidays and d not in pardoned and not any(s <= d <= e for s, e in away)}


def late_days(user_id: str, month: str) -> list:
    """Sorted dates with a check-in at 11:30 or later (late or after-noon)."""
    return sorted(_flagged(user_id, month))


def _window_days(user_id: str, month: str) -> list:
    """Late days in the 11:30-12:00 window: the ones that use the free allowance."""
    return [d for d, cin in sorted(_flagged(user_id, month).items()) if cin < CUTOFF]


def half_days(user_id: str, month: str) -> set:
    """Days counted as a half day: any check-in at 12:00 or later, plus 11:30-12:00
    arrivals beyond the monthly allowance."""
    flagged = _flagged(user_id, month)
    window = [d for d, cin in sorted(flagged.items()) if cin < CUTOFF]
    return {d for d, cin in flagged.items() if cin >= CUTOFF} | set(window[ALLOWED_PER_MONTH:])


def _clock(value: str) -> str:
    hour, minute = (int(p) for p in value.split(":")[:2])
    return f"{hour % 12 or 12}:{minute:02d} {'AM' if hour < 12 else 'PM'}"


def _info(user_id: str, day: str) -> dict | None:
    """{number, checkin} if `day` is a late day for this person, else None."""
    month = day[:7]
    flagged = _flagged(user_id, month)
    if day not in flagged:
        return None
    cin = flagged[day]
    if cin >= CUTOFF:
        return {"number": 0, "checkin": cin, "after_noon": True}
    return {"number": _window_days(user_id, month).index(day) + 1, "checkin": cin,
            "after_noon": False}


def _label(day: str) -> str:
    d = date.fromisoformat(day)
    return f"{d.strftime('%a')} {d.day} {d.strftime('%b')}"


def message(user_id: str, day: str, info: dict) -> str:
    month = date.fromisoformat(day).strftime("%B")
    if info.get("after_noon"):
        head = f"You checked in at {_clock(info['checkin'])} on {_label(day)}, after 12:00 PM."
        what = "Check-ins after 12:00 PM are counted as a half day, so this day is marked as a half day."
    elif info["number"] < ALLOWED_PER_MONTH:
        head = f"You checked in at {_clock(info['checkin'])} on {_label(day)}, after 11:30 AM."
        what = (f"This is late arrival {info['number']} of {ALLOWED_PER_MONTH} free ones in {month}. "
                "Warning: once they are used up, a check-in after 11:30 AM is marked as a half day.")
    elif info["number"] == ALLOWED_PER_MONTH:
        head = f"You checked in at {_clock(info['checkin'])} on {_label(day)}, after 11:30 AM."
        what = (f"This is late arrival {info['number']} of {ALLOWED_PER_MONTH} free ones in {month}, "
                "so your free late arrivals are now used up. Warning: from now on, a check-in "
                "after 11:30 AM this month is marked as a half day.")
    else:
        head = f"You checked in at {_clock(info['checkin'])} on {_label(day)}, after 11:30 AM."
        what = (f"Your {ALLOWED_PER_MONTH} free late arrivals for {month} are used up, "
                "so this day is marked as a half day.")
    contact = "Vidit or Kshitij" if user_id == leave_store.HR_ID else "Noorish"
    return f"{head}\n{what}\nIf this is wrong or there was a reason, please contact {contact}."


def _hr_message(name: str, day: str, info: dict, user_id: str = "") -> str:
    month = date.fromisoformat(day).strftime("%B")
    head = f"{name} checked in at {_clock(info['checkin'])} on {_label(day)}."
    n = info["number"]
    if info.get("after_noon"):
        out = f"{head}\nAfter 12:00 PM: marked as a half day."
    elif n <= ALLOWED_PER_MONTH:
        out = (f"{head}\nLate arrival {n} of {ALLOWED_PER_MONTH} free ones in {month} "
               "(11:30 AM to 12:00 PM, warning only).")
    else:
        out = f"{head}\nFree late arrivals for {month} are used up: this day is marked as a half day."
    if user_id:
        dates = late_days(user_id, day[:7])
        if len(dates) > 1:
            out += "\nLate days: " + ", ".join(_label(d) for d in dates)
    return out


def notify(user_id: str, day: str) -> bool:
    """Warn the person and tell Noorish about one late day, once. True if sent now."""
    people = _people()
    if user_id not in people:
        return False
    info = _info(user_id, day)
    if not info:
        return False
    conn = _db()
    try:
        with conn:
            claimed = conn.execute("INSERT OR IGNORE INTO late_notices (user_id, day) VALUES (?,?)",
                                   (user_id, day)).rowcount > 0
    finally:
        conn.close()
    if not claimed:
        return False
    try:
        import wa_outbox
        person = people[user_id]
        jid = wa_outbox.wa_jid(person.get("whatsapp", ""))
        if jid:
            wa_outbox.enqueue(jid, "*Late check-in warning*\n\n" + message(user_id, day, info))
        # Noorish's own late days go to the founders
        to_tell = sorted(EXEMPT_IDS) if user_id == leave_store.HR_ID else [leave_store.HR_ID]
        text = "*Late check-in*\n\n" + _hr_message(person.get("name") or user_id, day, info, user_id)
        for boss in to_tell:
            boss_jid = wa_outbox.wa_jid(people.get(boss, {}).get("whatsapp", ""))
            if boss_jid:
                wa_outbox.enqueue(boss_jid, text)
    except Exception:
        logger.exception("late_rule: could not queue for %s", user_id)
        conn = _db()
        try:
            with conn:
                conn.execute("DELETE FROM late_notices WHERE user_id=? AND day=?", (user_id, day))
        finally:
            conn.close()
        return False
    return True


def sweep(day: str | None = None) -> int:
    """Scheduler tick: notify every late check-in of `day` not yet handled."""
    if day is None:
        from utils import today_ist
        day = today_ist()
    sent = 0
    for user_id in _people():
        try:
            sent += notify(user_id, day)
        except Exception:
            logger.exception("late_rule: sweep failed for %s", user_id)
    return sent


def pending_for(user_id: str, today: str | None = None) -> list:
    """Unread warning cards that are still true. A late check-in today is recorded
    here too, so the card appears on the very page load that checked them in."""
    if today is None:
        from utils import today_ist
        today = today_ist()
    notify(user_id, today)
    since = (date.fromisoformat(today) - timedelta(days=SHOW_DAYS)).isoformat()
    conn = _db()
    try:
        rows = conn.execute(
            "SELECT id, day FROM late_notices WHERE user_id=? AND seen_at IS NULL AND day >= ? "
            "ORDER BY day", (user_id, since)).fetchall()
    finally:
        conn.close()
    out = []
    for notice_id, day in rows:
        info = _info(user_id, day)
        if info:
            out.append({"id": notice_id, "day": day, "title": "Late check-in warning",
                        "message": message(user_id, day, info),
                        "seen_url": f"/api/late-notices/{notice_id}/seen"})
    return out


def dismiss(user_id: str, notice_id: int) -> bool:
    conn = _db()
    try:
        with conn:
            return conn.execute(
                "UPDATE late_notices SET seen_at=datetime('now') "
                "WHERE id=? AND user_id=? AND seen_at IS NULL", (notice_id, user_id)).rowcount > 0
    finally:
        conn.close()
