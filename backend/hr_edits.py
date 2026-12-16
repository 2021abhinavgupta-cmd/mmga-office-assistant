"""Corrections to a person's day: in/out times, outside office work, excusing a
late arrival, or removing a wrong entry (owner request, 2026-12-16). The person
asks for it from their own calendar; nothing changes until Noorish approves.
Noorish can also change anyone's day herself, her own included. Every applied change is logged with the old
and new state.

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
# leave and work from home already have their own apply-then-approve flow
REQUESTABLE = ("times", "office_work", "excuse_late", "remove")
_REMOVABLE = {"leave": "leave", "wfh": "work from home", "office_work": "outside office work",
              "excuse_late": "late excuse", "times": "in/out times"}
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
    if not cout:    # blank Out keeps what is recorded, it never wipes it
        row = conn.execute("SELECT checkout_time FROM daily_attendance WHERE user_id=? AND date=?",
                           (user_id, day)).fetchone()
        cout = (row[0] or "")[:5] if row else ""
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


def _checked(user_id: str, day: str, action: str) -> None:
    if user_id not in {p["id"] for p in people()}:
        raise ValueError("Unknown person.")
    try:
        date.fromisoformat(day)
    except (TypeError, ValueError):
        raise ValueError("Pick a real date.")
    if action not in ACTIONS:
        raise ValueError("Unknown change.")


def _mutate(conn, user_id: str, day: str, action: str, data: dict, reason: str,
            editor_id: str, before: dict) -> str:
    """Write one correction on `conn` (the caller commits or rolls back) and say
    what it did."""
    if action == "times":
        return _set_times(conn, user_id, day, data)
    if action in ("leave", "wfh"):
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
        return what
    if action in ("office_work", "excuse_late"):
        if action == "office_work" and before["leave"]:
            raise ValueError("There is leave on that day. Remove it first.")
        conn.execute("INSERT OR IGNORE INTO hr_day_marks (user_id, day, kind, reason, created_by) "
                     "VALUES (?,?,?,?,?)", (user_id, day, action, reason, editor_id))
        return ("marked as outside office work (full day)" if action == "office_work"
                else "late arrival excused")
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
    return f"{_REMOVABLE[target]} removed"


def _write_conn():
    conn = get_connection()
    leave_store._ensure(conn)
    leave_store._ensure_overtime_ledger(conn)
    return conn


def apply_edit(editor_id: str, user_id: str, day: str, action: str, data: dict,
               reason: str = "") -> dict:
    """Make one correction. Raises PermissionError (not Noorish) or ValueError
    (with a message a person can read)."""
    if editor_id != EDITOR_ID:
        raise PermissionError("Only Noorish can edit attendance.")
    _checked(user_id, day, action)
    reason = str(reason or "").strip()[:300]
    before = day_state(user_id, day)

    conn = _write_conn()
    try:
        with conn:
            what = _mutate(conn, user_id, day, action, data, reason, editor_id, before)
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
    return {"message": what[0].upper() + what[1:], "state": after}


def edit_for(editor_id: str, user_id: str, day: str, action: str, data: dict,
             reason: str = "") -> dict:
    """Noorish changes a day herself; the person is told."""
    out = apply_edit(editor_id, user_id, day, action, data, reason)
    if user_id != editor_id:
        note = str(reason or "").strip()[:300]
        text = f"Noorish updated your {day}: {out['message'][0].lower() + out['message'][1:]}."
        _tell(user_id, f"{text} Reason: {note}" if note else text)
    return {"pending": False, **out}


def _summary(action: str, data: dict) -> str:
    if action == "times":
        cin, cout = str(data.get("checkin") or ""), str(data.get("checkout") or "")
        return f"times {cin} - {cout}" if cout else f"in time {cin}"
    if action == "remove":
        return f"remove {_REMOVABLE.get(data.get('what'), 'entry')}"
    return {"office_work": "outside office work (full day)",
            "excuse_late": "excuse late arrival"}[action]


def request_change(user_id: str, day: str, action: str, data: dict, reason: str) -> dict:
    """A person asks for a correction to their own day. Noorish's own apply at once."""
    if action not in REQUESTABLE:
        raise ValueError("Apply for leave or work from home from the calendar."
                         if action in ("leave", "wfh") else "Unknown change.")
    _checked(user_id, day, action)
    if day > _today():
        raise ValueError("Only today or a past day can be corrected.")
    reason = str(reason or "").strip()[:300]
    if user_id == EDITOR_ID:
        return {"pending": False, **apply_edit(EDITOR_ID, user_id, day, action, data, reason)}
    if not reason:
        raise ValueError("Say why, so Noorish can approve it.")
    payload = {k: str(data.get(k) or "").strip() for k in ("checkin", "checkout", "what") if data.get(k)}

    conn = _write_conn()
    try:   # try the change and undo it, so a request that can't work is refused now
        _mutate(conn, user_id, day, action, payload, reason, EDITOR_ID, day_state(user_id, day))
    finally:
        conn.rollback()
        conn.close()

    what = payload.get("what", "")
    conn = get_connection()
    try:
        with conn:
            # asking again about the same thing replaces the earlier request
            for rid, old in conn.execute(
                    "SELECT id, payload FROM day_requests WHERE user_id=? AND day=? AND action=? "
                    "AND status='pending'", (user_id, day, action)).fetchall():
                if json.loads(old or "{}").get("what", "") == what:
                    conn.execute("UPDATE day_requests SET status='cancelled' WHERE id=?", (rid,))
            rid = conn.execute(
                "INSERT INTO day_requests (user_id, day, action, payload, reason) VALUES (?,?,?,?,?)",
                (user_id, day, action, json.dumps(payload), reason)).lastrowid
    finally:
        conn.close()
    name = next(p["name"] for p in people() if p["id"] == user_id)
    _tell(EDITOR_ID, f"{name} asks to correct {day}: {_summary(action, payload)}. Reason: {reason}. "
                     "Approve or reject it on the Lumina Calendar.")
    return {"pending": True, "request_id": rid, "message": "Sent to Noorish for approval"}


def pending_requests(user_id: str | None = None) -> list:
    """Requests waiting for Noorish, everyone's or one person's."""
    sql = "SELECT id, user_id, day, action, payload, reason FROM day_requests WHERE status='pending'"
    conn = get_connection()
    try:
        rows = conn.execute(sql + (" AND user_id=?" if user_id else "") + " ORDER BY day, id",
                            (user_id,) if user_id else ()).fetchall()
    finally:
        conn.close()
    return [{"id": r[0], "user_id": r[1], "day": r[2], "action": r[3], "reason": r[5],
             "summary": _summary(r[3], json.loads(r[4] or "{}"))} for r in rows]


def _move(request_id: int, to: str, frm: str = "pending", by: str = "", note: str = "") -> bool:
    conn = get_connection()
    try:
        with conn:
            return conn.execute(
                "UPDATE day_requests SET status=?, decided_by=?, note=?, decided_at=datetime('now') "
                "WHERE id=? AND status=?", (to, by, note, request_id, frm)).rowcount == 1
    finally:
        conn.close()


def _request_row(request_id: int):
    conn = get_connection()
    try:
        return conn.execute("SELECT user_id, day, action, payload, reason FROM day_requests WHERE id=?",
                            (request_id,)).fetchone()
    finally:
        conn.close()


def decide_request(approver_id: str, request_id: int, approve: bool, note: str = "") -> dict:
    """Noorish approves (the change is made) or rejects a request."""
    if approver_id != EDITOR_ID:
        raise PermissionError("Only Noorish can approve corrections.")
    row = _request_row(request_id)
    # claimed first, so two clicks can't apply it twice
    if not row or not _move(request_id, "deciding", by=approver_id):
        raise ValueError("That request is no longer waiting.")
    user_id, day, action, payload, reason = row
    data = json.loads(payload or "{}")
    note = str(note or "").strip()[:300]
    if approve:
        try:
            apply_edit(EDITOR_ID, user_id, day, action, data, reason)
        except Exception:
            _move(request_id, "pending", frm="deciding")
            raise
    _move(request_id, "approved" if approve else "rejected", frm="deciding", by=approver_id, note=note)
    text = (f"Noorish {'approved' if approve else 'did not approve'} your correction for {day}: "
            f"{_summary(action, data)}.")
    _tell(user_id, f"{text} Note: {note}" if note else text)
    return {"message": "Approved" if approve else "Rejected"}


def cancel_request(user_id: str, request_id: int) -> None:
    row = _request_row(request_id)
    if not row or row[0] != user_id:
        raise PermissionError("That is not your request.")
    if not _move(request_id, "cancelled", by=user_id):
        raise ValueError("That request is no longer waiting.")


def _tell(user_id: str, text: str) -> None:
    """Best effort: a failed message never undoes anything."""
    try:
        import wa_outbox
        from utils import _load_employees
        number = next((e.get("whatsapp", "") for e in _load_employees().get("employees", [])
                       if e.get("id") == user_id), "")
        jid = wa_outbox.wa_jid(number)
        if jid:
            wa_outbox.enqueue(jid, text)
    except Exception:
        logger.exception("hr_edits: could not tell %s", user_id)
