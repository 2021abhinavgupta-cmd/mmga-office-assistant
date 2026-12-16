"""Noorish's corrections to anyone's day (owner request, 2026-12-16): fix in/out
times, mark leave or work from home for someone who never applied, mark outside
office work, excuse a late arrival, or remove a wrong entry. Only HR may, her own
days included. Every change is logged with the old and new state and the person
is told on WhatsApp.

The calendar, leave balance, late rule, attendance Excel and overtime all read the
same tables, so nothing is recalculated here except that day's overtime."""
from __future__ import annotations

import json
import logging
import re
from datetime import date, timedelta

from db import get_connection
import leave_store

logger = logging.getLogger(__name__)

EDITOR_ID = "emp009"            # Noorish
ACTIONS = ("times", "leave", "wfh", "office_work", "excuse_late", "remove")
_INACTIVE = {"inactive", "disabled", "left", "removed", "archived", "former"}
_HHMM = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def _today() -> str:
    from utils import today_ist
    return today_ist()


def people() -> list:
    from utils import _load_employees
    return [{"id": e.get("id"), "name": e.get("name", "")}
            for e in _load_employees().get("employees", [])
            if str(e.get("status", "active")).strip().lower() not in _INACTIVE]


def marked_days(user_id: str, *kinds: str) -> set:
    """Days carrying any of these HR marks ('office_work', 'excuse_late')."""
    conn = get_connection()
    try:
        rows = conn.execute(
            f"SELECT day FROM hr_day_marks WHERE user_id=? AND kind IN ({','.join('?' * len(kinds))})",
            (user_id, *kinds)).fetchall()
    except Exception:
        logger.exception("hr_edits: day marks unavailable")
        return set()
    finally:
        conn.close()
    return {r[0] for r in rows}


def day_state(user_id: str, day: str) -> dict:
    conn = get_connection()
    try:
        leave_store._ensure(conn)
        att = conn.execute("SELECT checkin_time, checkout_time FROM daily_attendance "
                           "WHERE user_id=? AND date=?", (user_id, day)).fetchone()
        rows = conn.execute(
            "SELECT COALESCE(leave_type,'full'), status FROM employee_leave WHERE user_id=? "
            "AND status IN ('approved','pending') AND start_date<=? AND end_date>=?",
            (user_id, day, day)).fetchall()
        marks = {r[0] for r in conn.execute(
            "SELECT kind FROM hr_day_marks WHERE user_id=? AND day=?", (user_id, day)).fetchall()}
    finally:
        conn.close()
    leave = next(({"type": r[0], "status": r[1]} for r in rows if r[0] != "wfh"), None)
    return {"checkin": (att[0] or "")[:5] if att else "",
            "checkout": (att[1] or "")[:5] if att else "",
            "leave": leave, "wfh": any(r[0] == "wfh" for r in rows),
            "office_work": "office_work" in marks, "excused": "excuse_late" in marks}


def _weekday_only(day: str) -> None:
    if date.fromisoformat(day).weekday() >= 5:
        raise ValueError("That day is a weekend.")


def _set_times(conn, user_id: str, day: str, data: dict) -> str:
    cin = str(data.get("checkin") or "").strip()
    cout = str(data.get("checkout") or "").strip()
    if day > _today():
        raise ValueError("Times can't be set for a future date.")
    if not _HHMM.match(cin) or (cout and not _HHMM.match(cout)):
        raise ValueError("Enter times as HH:MM.")
    if cout and cout <= cin:
        raise ValueError("Out time must be after In time.")
    cin_s, cout_s = cin + ":00", (cout + ":00") if cout else None
    conn.execute(
        "INSERT INTO daily_attendance (user_id, date, checkin_time, checkout_time) VALUES (?,?,?,?) "
        "ON CONFLICT(user_id, date) DO UPDATE SET checkin_time=excluded.checkin_time, "
        "checkout_time=excluded.checkout_time", (user_id, day, cin_s, cout_s))
    _sync_overtime(conn, user_id, day, cin_s, cout_s)
    return f"times set to {cin} - {cout or 'no out time'}"


def _sync_overtime(conn, user_id: str, day: str, checkin, checkout) -> None:
    """Bring that day's overtime in line with the corrected times. Hours already
    turned into a leave day are left alone."""
    row = conn.execute("SELECT id, converted_at FROM overtime_ledger WHERE user_id=? AND date=?",
                       (user_id, day)).fetchone()
    hours = leave_store._hours_worked(checkin, checkout)
    if row and row[1]:
        return
    if hours is None:
        if row:
            conn.execute("DELETE FROM overtime_ledger WHERE id=?", (row[0],))
        return
    extra = leave_store._overtime_hours_for(hours)
    if row:
        conn.execute("UPDATE overtime_ledger SET worked_hours=?, ot_hours=? WHERE id=?",
                     (hours, extra, row[0]))
    elif day < _today():      # today's row is written by the nightly sweep
        conn.execute("INSERT INTO overtime_ledger (user_id, date, worked_hours, ot_hours) "
                     "VALUES (?,?,?,?)", (user_id, day, hours, extra))


def _add_leave(conn, user_id: str, day: str, leave_type: str, reason: str, editor: str) -> None:
    conn.execute(
        "INSERT INTO employee_leave (user_id, start_date, end_date, reason, created_by, status, "
        "leave_type, approved_by, approved_at) VALUES (?,?,?,?,?,'approved',?,?,datetime('now'))",
        (user_id, day, day, reason, editor, leave_type, editor))


def _remove_leave(conn, user_id: str, day: str, wfh: bool) -> int:
    """Take one day out of any live request covering it. The old row is kept as
    'cancelled'; the other days of a longer request are written back as they were."""
    rows = conn.execute(
        "SELECT id, start_date, end_date, reason, created_by, status, COALESCE(leave_type,'full'), "
        "approved_by, approved_at FROM employee_leave WHERE user_id=? AND status IN ('approved','pending') "
        "AND start_date<=? AND end_date>=? AND (COALESCE(leave_type,'full')='wfh')=?",
        (user_id, day, day, 1 if wfh else 0)).fetchall()
    d = date.fromisoformat(day)
    for lid, sd, ed, reason, by, status, kind, approved_by, approved_at in rows:
        conn.execute("UPDATE employee_leave SET status='cancelled' WHERE id=?", (lid,))
        for start, end in ((sd, (d - timedelta(days=1)).isoformat()),
                           ((d + timedelta(days=1)).isoformat(), ed)):
            if start <= end:
                conn.execute(
                    "INSERT INTO employee_leave (user_id, start_date, end_date, reason, created_by, "
                    "status, leave_type, approved_by, approved_at) VALUES (?,?,?,?,?,?,?,?,?)",
                    (user_id, start, end, reason, by, status, kind, approved_by, approved_at))
    return len(rows)


def apply_edit(editor_id: str, user_id: str, day: str, action: str, data: dict,
               reason: str = "") -> dict:
    """Make one correction. Raises PermissionError (not Noorish) or ValueError
    (with a message she can read)."""
    if editor_id != EDITOR_ID:
        raise PermissionError("Only Noorish can edit attendance.")
    if user_id not in {p["id"] for p in people()}:
        raise ValueError("Unknown person.")
    try:
        date.fromisoformat(day)
    except (TypeError, ValueError):
        raise ValueError("Pick a real date.")
    if action not in ACTIONS:
        raise ValueError("Unknown change.")
    reason = str(reason or "").strip()[:300]
    before = day_state(user_id, day)

    conn = get_connection()
    try:
        leave_store._ensure(conn)
        leave_store._ensure_overtime_ledger(conn)
        with conn:
            if action == "times":
                what = _set_times(conn, user_id, day, data)
            elif action in ("leave", "wfh"):
                _weekday_only(day)
                if action == "leave":
                    kind = data.get("leave_type") or "full"
                    if kind not in ("full", "half"):
                        raise ValueError("Leave is full or half day.")
                    if before["leave"]:
                        raise ValueError("There is already leave on that day. Remove it first.")
                    what = "half-day leave marked" if kind == "half" else "leave marked"
                else:
                    kind = "wfh"
                    if before["wfh"]:
                        raise ValueError("Work from home is already marked.")
                    what = "work from home marked"
                _add_leave(conn, user_id, day, kind, reason, editor_id)
            elif action in ("office_work", "excuse_late"):
                if action == "office_work" and before["leave"]:
                    raise ValueError("There is leave on that day. Remove it first.")
                conn.execute("INSERT OR IGNORE INTO hr_day_marks (user_id, day, kind, reason, created_by) "
                             "VALUES (?,?,?,?,?)", (user_id, day, action, reason, editor_id))
                what = ("marked as outside office work (full day)" if action == "office_work"
                        else "late arrival excused")
            else:
                target = data.get("what")
                if target in ("leave", "wfh"):
                    if not _remove_leave(conn, user_id, day, target == "wfh"):
                        raise ValueError("Nothing to remove on that day.")
                elif target in ("office_work", "excuse_late"):
                    conn.execute("DELETE FROM hr_day_marks WHERE user_id=? AND day=? AND kind=?",
                                 (user_id, day, target))
                elif target == "times":
                    conn.execute("UPDATE daily_attendance SET checkin_time=NULL, checkout_time=NULL "
                                 "WHERE user_id=? AND date=?", (user_id, day))
                    _sync_overtime(conn, user_id, day, None, None)
                else:
                    raise ValueError("Say what to remove.")
                what = {"leave": "leave removed", "wfh": "work from home removed",
                        "office_work": "outside office work removed",
                        "excuse_late": "late excuse removed", "times": "in/out times removed"}[target]
    finally:
        conn.close()

    after = day_state(user_id, day)
    conn = get_connection()
    try:
        with conn:
            conn.execute("INSERT INTO hr_edit_log (user_id, day, action, old_value, new_value, reason, editor) "
                         "VALUES (?,?,?,?,?,?,?)",
                         (user_id, day, action, json.dumps(before), json.dumps(after), reason, editor_id))
    finally:
        conn.close()
    if user_id != editor_id:
        _tell(user_id, day, what, reason)
    return {"message": what[0].upper() + what[1:], "state": after}


def _tell(user_id: str, day: str, what: str, reason: str) -> None:
    """Best effort: a failed message never undoes the correction."""
    try:
        import wa_outbox
        from utils import _load_employees
        number = next((e.get("whatsapp", "") for e in _load_employees().get("employees", [])
                       if e.get("id") == user_id), "")
        jid = wa_outbox.wa_jid(number)
        if jid:
            text = f"Noorish updated your {day}: {what}."
            if reason:
                text += f" Reason: {reason}"
            wa_outbox.enqueue(jid, text)
    except Exception:
        logger.exception("hr_edits: could not tell %s", user_id)
