"""
My Profile records: verified XP, badges, rewards and profile settings.

XP exists only when a second person confirms work through a logged-in route.
The standup data used to find that work is NOT trusted for identity (those
routes take user ids from the request), so nothing becomes XP by itself.
Every caller passes ids taken from the real session.
"""
from __future__ import annotations

import json
import logging
from contextlib import contextmanager
from datetime import date
from pathlib import Path

from db import get_connection
import profile_stats
import utils

logger = logging.getLogger(__name__)

APPROVERS = ("emp001", "emp004")
CONFIG_PATH = Path(__file__).parent.parent / "config" / "profile.json"
_INACTIVE = {"inactive", "disabled", "left", "removed", "archived", "former"}

_DDL = (
    """CREATE TABLE IF NOT EXISTS xp_events (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id TEXT NOT NULL, source TEXT NOT NULL, source_key TEXT NOT NULL,
        row_ids TEXT DEFAULT '[]', title TEXT DEFAULT '', points INTEGER NOT NULL,
        task_date TEXT, confirmed_by TEXT NOT NULL, awarded_on TEXT NOT NULL,
        voided_by TEXT, voided_reason TEXT, voided_at TEXT,
        UNIQUE(user_id, source_key))""",
    """CREATE TABLE IF NOT EXISTS xp_dismissals (
        user_id TEXT NOT NULL, source_key TEXT NOT NULL, row_ids TEXT DEFAULT '[]',
        dismissed_by TEXT NOT NULL, dismissed_on TEXT NOT NULL,
        UNIQUE(user_id, source_key))""",
)


class ProfileError(Exception):
    def __init__(self, message: str, status: int):
        super().__init__(message)
        self.status = status


def _conn():
    conn = get_connection()
    for ddl in _DDL:
        conn.execute(ddl)
    conn.commit()
    return conn


@contextmanager
def _write():
    """One writer at a time, so two simultaneous taps cannot both pass a
    "not done yet" check or the daily cap."""
    conn = _conn()
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    finally:
        conn.close()


def _query(sql: str, args=()) -> list:
    conn = _conn()
    try:
        return conn.execute(sql, args).fetchall()
    finally:
        conn.close()


def load_config() -> dict:
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))


def active_people() -> dict:
    return {e["id"]: {"name": e.get("name") or e["id"], "role": e.get("role") or "",
                      "whatsapp": e.get("whatsapp") or ""}
            for e in utils._load_employees().get("employees", [])
            if str(e.get("status", "active")).strip().lower() not in _INACTIVE}


# ── which work can earn XP ────────────────────────────────────────────

def _assigner_id(task: dict, people: dict) -> str:
    """The one active person, other than the owner, whose whole name is on
    the task. standup_tasks stores a name, so an ambiguous one counts for nobody."""
    name = (task["assigner_name"] or "").strip().lower()
    ids = [i for i, p in people.items() if name and p["name"].strip().lower() == name]
    return ids[0] if len(ids) == 1 and ids[0] != task["user_id"] else ""


def _is_eligible(task: dict, cfg: dict, today: str) -> bool:
    launch, done = cfg.get("launch_date"), task["done_date"]
    if task["status"] != "done" or not launch or done < launch:
        return False
    age = (date.fromisoformat(today) - date.fromisoformat(done)).days
    return 0 <= age <= cfg["confirm_days"]


def _handled(conn, user_id: str) -> tuple:
    """(keys, row ids) already confirmed or dismissed. Row ids catch a task
    that was renamed afterwards and so has a new key."""
    keys, rows = set(), set()
    for table in ("xp_events", "xp_dismissals"):
        for key, row_ids in conn.execute(
                f"SELECT source_key, row_ids FROM {table} WHERE user_id=?", (user_id,)):
            keys.add(key)
            rows.update(json.loads(row_ids or "[]"))
    return keys, rows


def _is_handled(task: dict, handled: tuple) -> bool:
    return task["key"] in handled[0] or bool(handled[1].intersection(task["row_ids"]))


def confirm_queue(viewer_id: str, today: str) -> list:
    people, cfg = active_people(), load_config()
    if not cfg.get("launch_date"):
        return []
    items = []
    for owner_id, owner in people.items():
        if owner_id == viewer_id:
            continue
        candidates = []
        for t in profile_stats.load_tasks(owner_id):
            assigner = _assigner_id(t, people)
            if assigner and _is_eligible(t, cfg, today) and \
                    (viewer_id == assigner or viewer_id in APPROVERS):
                candidates.append((t, assigner))
        if not candidates:
            continue
        conn = _conn()
        try:
            handled = _handled(conn, owner_id)
        finally:
            conn.close()
        items += [{"user_id": owner_id, "name": owner["name"], "task_key": t["key"],
                   "title": t["title"], "done_date": t["done_date"],
                   "assigner_name": people[a]["name"]}
                  for t, a in candidates if not _is_handled(t, handled)]
    items.sort(key=lambda i: (i["done_date"], i["name"]), reverse=True)
    return items


def _reviewable(viewer_id: str, owner_id: str, task_key: str, today: str) -> tuple:
    if viewer_id == owner_id:
        raise ProfileError("You can't confirm your own work.", 403)
    people, cfg = active_people(), load_config()
    task = next((t for t in profile_stats.load_tasks(owner_id) if t["key"] == task_key), None) \
        if owner_id in people else None
    assigner = _assigner_id(task, people) if task else ""
    if not assigner or not _is_eligible(task, cfg, today):
        raise ProfileError("That task can't earn XP.", 409)
    if viewer_id not in people or (viewer_id != assigner and viewer_id not in APPROVERS):
        raise ProfileError("Only the person who assigned it, Vidit or Kshitij can confirm it.", 403)
    return task, cfg


def confirm(viewer_id: str, owner_id: str, task_key: str, today: str) -> dict:
    task, cfg = _reviewable(viewer_id, owner_id, task_key, today)
    with _write() as conn:
        if _is_handled(task, _handled(conn, owner_id)):
            raise ProfileError("That task was already reviewed.", 409)
        paid = conn.execute(
            "SELECT COUNT(*) FROM xp_events WHERE user_id=? AND source='task' AND task_date=? "
            "AND points>0 AND voided_by IS NULL", (owner_id, task["done_date"])).fetchone()[0]
        points = cfg["task_xp"] if paid < cfg["daily_task_cap"] else 0
        conn.execute(
            "INSERT INTO xp_events (user_id, source, source_key, row_ids, title, points, "
            "task_date, confirmed_by, awarded_on) VALUES (?,'task',?,?,?,?,?,?,?)",
            (owner_id, task["key"], json.dumps(task["row_ids"]), task["title"], points,
             task["done_date"], viewer_id, today))
    return {"points": points}


def dismiss(viewer_id: str, owner_id: str, task_key: str, today: str) -> None:
    task, _ = _reviewable(viewer_id, owner_id, task_key, today)
    with _write() as conn:
        if _is_handled(task, _handled(conn, owner_id)):
            raise ProfileError("That task was already reviewed.", 409)
        conn.execute(
            "INSERT INTO xp_dismissals (user_id, source_key, row_ids, dismissed_by, dismissed_on) "
            "VALUES (?,?,?,?,?)",
            (owner_id, task["key"], json.dumps(task["row_ids"]), viewer_id, today))


# ── levels ────────────────────────────────────────────────────────────

def total_xp(user_id: str) -> int:
    return _query("SELECT COALESCE(SUM(points),0) FROM xp_events "
                  "WHERE user_id=? AND voided_by IS NULL", (user_id,))[0][0]


def level_for(xp: int, cfg: dict) -> dict:
    levels = sorted(cfg["levels"], key=lambda lv: lv["xp"])
    i = max(n for n, lv in enumerate(levels) if xp >= lv["xp"])
    return {"level": levels[i]["level"], "name": levels[i]["name"], "xp": xp,
            "floor": levels[i]["xp"],
            "next": levels[i + 1]["xp"] if i + 1 < len(levels) else None}
