"""Next-working-day attendance reminder.

If someone had no login, was counted as a half day, or never checked out, they
are told the next working morning: a WhatsApp DM (wa_outbox) and a card in
Lumina (frontend/attendance-notice.js), both asking them to contact Noorish.

Rails: runs 10:00-13:00 IST on working days; one notice per person per day;
silent if nobody at all logged in that day (that means Lumina was down or the
holiday was never marked); skips approved or still-pending leave, people who had
not joined yet, and the two founders. The wording is rebuilt from the live
record, so a corrected time or a late-approved leave removes the card.
"""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta

from db import get_connection
import leave_store

logger = logging.getLogger(__name__)

EXEMPT_IDS = {"emp001", "emp004"}      # Vidit, Kshitij (also exempt from check-out nudges)
WINDOW = ("10:00", "13:00")
SHOW_DAYS = 7                          # a card nobody closes stops showing after this
_INACTIVE = {"inactive", "disabled", "left", "removed", "archived", "former"}

_DDL = """CREATE TABLE IF NOT EXISTS attendance_notices (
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


def _people() -> list:
    from utils import _load_employees
    return [e for e in _load_employees().get("employees", [])
            if str(e.get("status", "active")).strip().lower() not in _INACTIVE]


def _is_holiday(day: date) -> bool:
    return day.isoformat() in leave_store._holiday_dates(day.isoformat(), day.isoformat())


def _is_working_day(day: date) -> bool:
    return day.weekday() < 5 and not _is_holiday(day)


def previous_working_day(today: date) -> date:
    day = today - timedelta(days=1)
    for _ in range(30):
        if _is_working_day(day):
            break
        day -= timedelta(days=1)
    return day


def problem(checkin, checkout) -> tuple | None:
    """('absent' | 'no_checkout' | 'half', hours) or None. Unreadable times are
    never reported: better silent than wrongly accusing someone."""
    if not checkin:
        return "absent", None
    if not checkout:
        return "no_checkout", None
    hours = leave_store._hours_worked(checkin, checkout)
    if hours is None or hours >= leave_store._FULL_DAY_HOURS:
        return None
    return "half", hours


def problems(day: str) -> dict:
    """{user_id: {kind, hours, checkin, checkout}} for everyone who should hear
    about `day`."""
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT user_id, checkin_time, checkout_time FROM daily_attendance WHERE date=?",
            (day,)).fetchall()
    finally:
        conn.close()
    seen = {r[0]: (r[1], r[2]) for r in rows}
    if not any(cin for cin, _ in seen.values()):
        return {}
    away = leave_store.on_leave_or_pending_ids(day)
    conn = get_connection()
    try:   # approved WFH counts as a full day even without a login
        wfh = {r[0] for r in conn.execute(
            "SELECT user_id FROM employee_leave WHERE status='approved' AND leave_type='wfh' "
            "AND start_date<=? AND end_date>=?", (day, day)).fetchall()}
    finally:
        conn.close()
    out = {}
    for e in _people():
        uid = e.get("id")
        joined = str(e.get("joined_date") or e.get("leave_year_start") or "")
        if not uid or uid in EXEMPT_IDS or uid in away or (joined and day < joined):
            continue
        checkin, checkout = seen.get(uid, (None, None))
        import hr_edits
        if day in hr_edits.marked_days(uid, "office_work"):
            continue                        # HR marked it as outside office work
        if not checkin and uid in wfh:
            continue
        found = problem(checkin, checkout)
        if found:
            out[uid] = {"kind": found[0], "hours": found[1],
                        "checkin": checkin, "checkout": checkout}
    return out


def _clock(value: str) -> str:
    try:
        hour, minute = (int(p) for p in value.split(":")[:2])
    except Exception:
        return str(value)
    return f"{hour % 12 or 12}:{minute:02d} {'AM' if hour < 12 else 'PM'}"


def message(user_id: str, day: str, info: dict, today: date) -> str:
    d = date.fromisoformat(day)
    label = f"{d.strftime('%a')} {d.day} {d.strftime('%b')}"
    when = f"Yesterday ({label})" if d == today - timedelta(days=1) else f"On {label}"
    full = f"{leave_store._FULL_DAY_HOURS:g}h"
    if info["kind"] == "absent":
        what = f"{when} no login was recorded for you. If you were on leave, apply for it in Calendar."
    elif info["kind"] == "no_checkout":
        what = (f"{when} you checked in at {_clock(info['checkin'])} but no check-out was "
                "recorded, so your hours could not be counted.")
    else:
        what = (f"{when} was counted as a half day: you checked in at {_clock(info['checkin'])} "
                f"and checked out at {_clock(info['checkout'])} "
                f"({leave_store.fmt_hm(info['hours'])}). A full day needs {full}.")
    contact = "Vidit or Kshitij" if user_id == leave_store.HR_ID else "Noorish"
    how = ("" if user_id == leave_store.HR_ID
           else " Or open Calendar, click that day and ask for a fix.")
    return f"{what}\nIf this is wrong or there was a reason, please contact {contact}.{how}"


def _claim(user_id: str, day: str) -> bool:
    conn = _db()
    try:
        with conn:
            return conn.execute("INSERT OR IGNORE INTO attendance_notices (user_id, day) VALUES (?,?)",
                                (user_id, day)).rowcount > 0
    finally:
        conn.close()


def _release(user_id: str, day: str) -> None:
    conn = _db()
    try:
        with conn:
            conn.execute("DELETE FROM attendance_notices WHERE user_id=? AND day=?", (user_id, day))
    finally:
        conn.close()


def _now() -> datetime:
    import week_digest
    return week_digest._ist_now()


def run_daily(now: datetime | None = None) -> dict:
    """Scheduler tick. `sent` counts WhatsApp messages queued."""
    result = {"day": "", "sent": 0, "noticed": 0}
    try:
        now = now or _now()
        if not (WINDOW[0] <= now.strftime("%H:%M") < WINDOW[1]) or not _is_working_day(now.date()):
            return result
        day = previous_working_day(now.date()).isoformat()
        result["day"] = day
        import wa_outbox
        numbers = {e.get("id"): e.get("whatsapp", "") for e in _people()}
        for uid, info in problems(day).items():
            if not _claim(uid, day):
                continue
            try:
                jid = wa_outbox.wa_jid(numbers.get(uid, ""))
                if jid:
                    wa_outbox.enqueue(jid, "*Attendance reminder*\n\n"
                                      + message(uid, day, info, now.date()))
                    result["sent"] += 1
                result["noticed"] += 1
            except Exception:
                logger.exception("attendance_notice: could not queue for %s", uid)
                _release(uid, day)  # the next tick tries again
    except Exception:
        logger.exception("attendance_notice: run failed")
    return result


def preview(now: datetime | None = None) -> dict:
    """What the next run would say, without sending or recording anything."""
    now = now or _now()
    day = previous_working_day(now.date()).isoformat()
    return {"day": day, "would_remind": [
        {"user_id": uid, "message": message(uid, day, info, now.date())}
        for uid, info in problems(day).items()]}


def pending_for(user_id: str, now: datetime | None = None) -> list:
    """This person's unread reminders that are still true."""
    now = now or _now()
    since = (now.date() - timedelta(days=SHOW_DAYS)).isoformat()
    conn = _db()
    try:
        rows = conn.execute(
            "SELECT id, day FROM attendance_notices WHERE user_id=? AND seen_at IS NULL "
            "AND day >= ? ORDER BY day", (user_id, since)).fetchall()
    finally:
        conn.close()
    out = []
    for notice_id, day in rows:
        info = problems(day).get(user_id)
        if info:
            out.append({"id": notice_id, "day": day,
                        "message": message(user_id, day, info, now.date())})
    return out


def dismiss(user_id: str, notice_id: int) -> bool:
    conn = _db()
    try:
        with conn:
            return conn.execute(
                "UPDATE attendance_notices SET seen_at=datetime('now') "
                "WHERE id=? AND user_id=? AND seen_at IS NULL",
                (notice_id, user_id)).rowcount > 0
    finally:
        conn.close()
