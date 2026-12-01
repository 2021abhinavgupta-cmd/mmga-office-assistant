"""
Read-only numbers for the My Profile page, from data Lumina already has.
Writes nothing. A pending standup task is copied to a new row every day, so
everything here counts TASKS (one lineage of rows), never rows.
"""
from __future__ import annotations

from datetime import date, timedelta

from db import get_connection
import leave_store

TARGETS = {"finisher": 100, "speed_demon": 5, "no_loose_ends": 30}
_CLEAN_DAYS_CHECKINS = 15
# Statuses that mean the person finished the work. Ticking a social-media task
# on standup saves "need_for_approval", not "done".
_FINISHED = {"done", "completed", "complete", "need_for_approval", "approved", "posted", "final"}


def _query(sql: str, args=()) -> list:
    conn = get_connection()
    try:
        return conn.execute(sql, args).fetchall()
    finally:
        conn.close()


def load_tasks(user_id: str) -> list:
    rows = _query(
        "SELECT id, date, title, status, carried_from, blocker, notion_id, due_date, delegated_from "
        "FROM standup_tasks WHERE user_id=? ORDER BY date, id", (user_id,))
    groups: dict = {}
    for r in rows:
        title = (r[2] or "").strip()
        key = f"n:{r[6]}" if r[6] else f"t:{r[4] or r[1]}|{title.lower()}"
        groups.setdefault(key, []).append(r)

    tasks = []
    for key, rs in groups.items():
        latest = rs[-1]
        done_dates = [r[1] for r in rs if r[3] in _FINISHED]
        if done_dates:
            status = "done"
        elif latest[3] in ("deleted", "delegated"):
            status = latest[3]
        else:
            status = "blocked" if (latest[5] or "").strip() else "pending"
        tasks.append({
            "key": key,
            "user_id": user_id,
            "title": (latest[2] or "").strip(),
            "status": status,
            "done_date": min(done_dates) if done_dates else None,
            "first_date": rs[0][1],
            "last_date": latest[1],
            "due_date": next((r[7] for r in reversed(rs) if r[7]), None),
            "assigner_name": next((r[8] for r in reversed(rs) if r[8]), ""),
            "row_ids": [r[0] for r in rs],
            "rows": [(r[1], r[3], r[7]) for r in rs],
        })
    return tasks


def _checkin_days(user_id: str) -> set:
    return {r[0] for r in _query(
        "SELECT date FROM daily_attendance WHERE user_id=? AND checkin_time IS NOT NULL "
        "AND checkin_time<>''", (user_id,))}


def _holidays() -> list:
    return _query("SELECT start_date, end_date FROM office_calendar WHERE kind='holiday'")


def _streak(user_id: str, today: str) -> int:
    present = _checkin_days(user_id)
    if not present:
        return 0
    holidays = _holidays()
    day, first, count = date.fromisoformat(today), min(present), 0
    while day.isoformat() >= first:
        d = day.isoformat()
        day -= timedelta(days=1)
        if date.fromisoformat(d).weekday() >= 5 or any(s <= d <= e for s, e in holidays):
            continue
        if leave_store.is_on_leave(user_id, d):
            continue
        if d in present:
            count += 1
        elif d != today:
            break
    return count


def stats(user_id: str, today: str) -> dict:
    tasks = load_tasks(user_id)
    done = [t for t in tasks if t["status"] == "done"]
    dated = [t for t in done if t["due_date"]]
    on_time = (round(100 * sum(t["done_date"] <= t["due_date"][:10] for t in dated) / len(dated))
               if dated else None)

    month = today[:7]
    m_done = m_open = m_blocked = 0
    for t in tasks:
        if t["status"] in ("deleted", "delegated") or not any(r[0][:7] == month for r in t["rows"]):
            continue
        if t["status"] == "done":
            if t["done_date"][:7] == month:
                m_done += 1
        elif t["status"] == "blocked":
            m_blocked += 1
        else:
            m_open += 1
    total = m_done + m_open + m_blocked
    return {
        "missions": len(done),
        "on_time_pct": on_time,
        "streak": _streak(user_id, today),
        "month": {"done": m_done, "total": total, "in_progress": m_open, "pending": m_blocked,
                  "pct": round(100 * m_done / total) if total else 0},
    }


def _badge(code: str, current: int, earned: bool | None = None) -> dict:
    target = TARGETS[code]
    return {"earned": current >= target if earned is None else earned,
            "current": min(current, target), "target": target}


def auto_badges(user_id: str, today: str) -> dict:
    tasks = load_tasks(user_id)
    done = [t for t in tasks if t["status"] == "done"]
    early = sum(1 for t in done if t["due_date"] and t["done_date"] < t["due_date"][:10])

    present = _checkin_days(user_id)
    started = min(list(present) + [t["first_date"] for t in tasks], default=None)
    overdue_days = {d for t in tasks for d, status, due in t["rows"]
                    if status == "pending" and due and due[:10] < d}
    clean, checked_in = 0, 0
    day = date.fromisoformat(today)
    while started and clean < TARGETS["no_loose_ends"]:
        d = day.isoformat()
        if d < started or d in overdue_days:
            break
        clean += 1
        checked_in += d in present
        day -= timedelta(days=1)

    return {
        "finisher": _badge("finisher", len(done)),
        "speed_demon": _badge("speed_demon", early),
        "no_loose_ends": _badge("no_loose_ends", clean,
                                clean >= TARGETS["no_loose_ends"] and checked_in >= _CLEAN_DAYS_CHECKINS),
    }
