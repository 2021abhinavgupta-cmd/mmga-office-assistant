"""Check in before 12:00 on working days (owner rule, 2026-12-07).

The first two late days in a calendar month are warnings; from the third, the
day is marked as a half day. The person is warned (Lumina card + WhatsApp) and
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

CUTOFF = "12:00:00"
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


def late_days(user_id: str, month: str) -> list:
    """Sorted late dates for one person in 'YYYY-MM'."""
    if user_id in EXEMPT_IDS:
        return []
    late = sorted(d for d, cin in _checkins(user_id, month).items()
                  if d >= START_DATE and cin >= CUTOFF and date.fromisoformat(d).weekday() < 5)
    if not late:
        return []
    holidays = leave_store._holiday_dates(late[0], late[-1])
    away = _leave_windows(user_id)
    return [d for d in late
            if d not in holidays and not any(s <= d <= e for s, e in away)]


def half_days(user_id: str, month: str) -> set:
    """Late dates beyond the monthly allowance."""
    return set(late_days(user_id, month)[ALLOWED_PER_MONTH:])


def _clock(value: str) -> str:
    hour, minute = (int(p) for p in value.split(":")[:2])
    return f"{hour % 12 or 12}:{minute:02d} {'AM' if hour < 12 else 'PM'}"


def _info(user_id: str, day: str) -> dict | None:
    """{number, checkin} if `day` is a late day for this person, else None."""
    month = day[:7]
    late = late_days(user_id, month)
    if day not in late:
        return None
    return {"number": late.index(day) + 1, "checkin": _checkins(user_id, month)[day]}


def _label(day: str) -> str:
    d = date.fromisoformat(day)
    return f"{d.strftime('%a')} {d.day} {d.strftime('%b')}"


def message(user_id: str, day: str, info: dict) -> str:
    month = date.fromisoformat(day).strftime("%B")
    head = f"You checked in at {_clock(info['checkin'])} on {_label(day)}, after the 12:00 PM cutoff."
    if info["number"] < ALLOWED_PER_MONTH:
        what = (f"This is late day {info['number']} of {ALLOWED_PER_MONTH} allowed in {month}. "
                f"Warning: if you check in after 12:00 PM again this month, that day will be marked "
                "as a half day.")
    elif info["number"] == ALLOWED_PER_MONTH:
        what = (f"This is late day {info['number']} of {ALLOWED_PER_MONTH} allowed in {month}, "
                "so your allowance is now used up. Warning: from now on, every late check-in "
                "this month is marked as a half day.")
    else:
        what = (f"Your {ALLOWED_PER_MONTH} late days for {month} are used up, "
                "so this day is marked as a half day.")
    contact = "Vidit or Kshitij" if user_id == leave_store.HR_ID else "Noorish"
    return f"{head}\n{what}\nIf this is wrong or there was a reason, please contact {contact}."


def _hr_message(name: str, day: str, info: dict, user_id: str = "") -> str:
    month = date.fromisoformat(day).strftime("%B")
    head = f"{name} checked in at {_clock(info['checkin'])} on {_label(day)}."
    n = info["number"]
    times = f"{n} time{'s' if n != 1 else ''}"
    if n <= ALLOWED_PER_MONTH:
        out = f"{head}\nLate {times} in {month} so far (warning only, {ALLOWED_PER_MONTH} allowed)."
    else:
        out = (f"{head}\nLate {times} in {month} so far: this day is marked as a half day "
               f"({n - ALLOWED_PER_MONTH} half day{'s' if n - ALLOWED_PER_MONTH != 1 else ''} this month).")
    if user_id and n > 1:
        dates = late_days(user_id, day[:7])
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
