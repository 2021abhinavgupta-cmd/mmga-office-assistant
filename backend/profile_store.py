"""
My Profile records: verified XP, badges, rewards and profile settings.

XP is earned by finishing standup tasks. No one has to confirm them: sync()
pays each finished task once, up to a daily cap, and long-running "boss"
tasks pay more. Founders can still void an entry. The standup data is not
trusted for identity, so every caller passes ids taken from the real session.
"""
from __future__ import annotations

import io
import json
import logging
import secrets
import time
from contextlib import contextmanager
from datetime import date, timedelta
from pathlib import Path

from PIL import Image, ImageOps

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
    """CREATE TABLE IF NOT EXISTS badge_awards (
        user_id TEXT NOT NULL, code TEXT NOT NULL, awarded_by TEXT NOT NULL,
        reason TEXT DEFAULT '', awarded_on TEXT NOT NULL,
        UNIQUE(user_id, code))""",
    """CREATE TABLE IF NOT EXISTS reward_claims (
        user_id TEXT NOT NULL, level INTEGER NOT NULL, title TEXT NOT NULL,
        decision TEXT NOT NULL, decided_by TEXT NOT NULL, decided_on TEXT NOT NULL,
        UNIQUE(user_id, level))""",
    """CREATE TABLE IF NOT EXISTS profile_settings (
        user_id TEXT PRIMARY KEY, quote TEXT DEFAULT '', photo TEXT DEFAULT '')""",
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


# ── which work earns XP ───────────────────────────────────────────────
# A finished standup task earns XP by itself. Nobody has to confirm it.
# A task that took BOSS_DAYS or more working days is a "boss task" and pays more.

def _working_days(start: str, end: str) -> int:
    """Weekdays after `start` up to and including `end`."""
    day, last, count = date.fromisoformat(start), date.fromisoformat(end), 0
    while day < last:
        day += timedelta(days=1)
        if day.weekday() < 5:
            count += 1
    return count


def _handled(conn, user_id: str) -> tuple:
    """(keys, row ids) that already have an XP entry or were dismissed. Row ids
    catch a task that was renamed afterwards and so has a new key."""
    keys, rows = set(), set()
    for table in ("xp_events", "xp_dismissals"):
        for key, row_ids in conn.execute(
                f"SELECT source_key, row_ids FROM {table} WHERE user_id=?", (user_id,)):
            keys.add(key)
            rows.update(json.loads(row_ids or "[]"))
    return keys, rows


def _is_handled(task: dict, handled: tuple) -> bool:
    return task["key"] in handled[0] or bool(handled[1].intersection(task["row_ids"]))


def sync(user_id: str, today: str) -> int:
    """Award XP for every finished task that has none yet. Returns the number
    of new entries. Safe to run again and again: a task is paid once."""
    cfg = load_config()
    launch = cfg.get("launch_date")
    if not launch or user_id not in active_people():
        return 0
    tasks = [t for t in profile_stats.load_tasks(user_id)
             if t["status"] == "done" and t["done_date"] and launch <= t["done_date"] <= today]
    if not tasks:
        return 0
    tasks.sort(key=lambda t: (t["done_date"], t["key"]))
    added = 0
    with _write() as conn:
        handled = _handled(conn, user_id)
        normal, boss = {}, {}
        for day, kind, n in conn.execute(
                "SELECT task_date, confirmed_by, COUNT(*) FROM xp_events WHERE user_id=? "
                "AND source='task' AND points>0 AND voided_by IS NULL GROUP BY task_date, confirmed_by",
                (user_id,)):
            (boss if kind == "boss" else normal)[day] = (boss if kind == "boss" else normal).get(day, 0) + n
        for t in tasks:
            if _is_handled(t, handled):
                continue
            day = t["done_date"]
            is_boss = _working_days(t["first_date"], day) >= cfg["boss_days"]
            if is_boss and boss.get(day, 0) < cfg["boss_daily_cap"]:
                points, kind = cfg["boss_xp"], "boss"
                boss[day] = boss.get(day, 0) + 1
            elif normal.get(day, 0) < cfg["daily_task_cap"]:
                points, kind = cfg["task_xp"], "auto"
                normal[day] = normal.get(day, 0) + 1
            else:
                points, kind = 0, "auto"
            conn.execute(
                "INSERT INTO xp_events (user_id, source, source_key, row_ids, title, points, "
                "task_date, confirmed_by, awarded_on) VALUES (?,'task',?,?,?,?,?,?,?)",
                (user_id, t["key"], json.dumps(t["row_ids"]), t["title"], points, day, kind, today))
            added += 1
    return added


_SYNC_EVERY = 30.0
_last_sync_all = 0.0


def sync_all(today: str, force: bool = False) -> None:
    """Sync everyone, at most once every 30 seconds. The raid and the team
    rank read all XP, so they need every person up to date."""
    global _last_sync_all
    now = time.monotonic()
    if not force and now - _last_sync_all < _SYNC_EVERY:
        return
    _last_sync_all = now
    for user_id in active_people():
        try:
            sync(user_id, today)
        except Exception:
            logger.exception("XP sync failed for %s", user_id)


def open_bosses(user_id: str, today: str) -> list:
    """Tasks still open that have already run long enough to be boss tasks."""
    cfg = load_config()
    recent = (date.fromisoformat(today) - timedelta(days=4)).isoformat()
    out = []
    for t in profile_stats.load_tasks(user_id):
        if t["status"] not in ("pending", "blocked") or t["last_date"] < recent:
            continue
        days = _working_days(t["first_date"], today)
        if days >= cfg["boss_days"]:
            out.append({"title": t["title"], "days": days})
    out.sort(key=lambda b: -b["days"])
    return out[:3]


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


# ── badges ────────────────────────────────────────────────────────────

def _require_approver(approver_id: str, user_id: str) -> None:
    if approver_id not in APPROVERS:
        raise ProfileError("Only Vidit or Kshitij can do that.", 403)
    if approver_id == user_id:
        raise ProfileError("You can't do that for yourself.", 403)


def _required_reason(reason) -> str:
    reason = " ".join(str(reason or "").split())[:200]
    if not reason:
        raise ProfileError("Write a short reason.", 400)
    return reason


def badges(user_id: str, today: str) -> list:
    auto = profile_stats.auto_badges(user_id, today)
    saved = {r[0]: r[1:] for r in _query(
        "SELECT code, reason, awarded_on FROM badge_awards WHERE user_id=?", (user_id,))}
    fresh = [code for code, p in auto.items() if p["earned"] and code not in saved]
    if fresh:
        # Saved the first time it is seen, so it is never taken away later.
        with _write() as conn:
            for code in fresh:
                conn.execute("INSERT OR IGNORE INTO badge_awards (user_id, code, awarded_by, awarded_on) "
                             "VALUES (?,?,'auto',?)", (user_id, code, today))
                saved[code] = ("", today)
    out = []
    for b in load_config()["badges"]:
        progress = auto.get(b["code"], {})
        reason, earned_on = saved.get(b["code"], ("", None))
        out.append({**b, "earned": b["code"] in saved, "current": progress.get("current"),
                    "target": progress.get("target"), "earned_on": earned_on, "reason": reason or ""})
    return out


def award_badge(approver_id: str, user_id: str, code: str, reason: str, today: str) -> None:
    _require_approver(approver_id, user_id)
    if user_id not in active_people():
        raise ProfileError("No such teammate.", 404)
    cfg = load_config()
    spec = next((b for b in cfg["badges"] if b["code"] == code and not b["auto"]), None)
    if not spec:
        raise ProfileError("That badge can't be awarded by hand.", 400)
    reason = _required_reason(reason)
    with _write() as conn:
        if conn.execute("SELECT 1 FROM badge_awards WHERE user_id=? AND code=?",
                        (user_id, code)).fetchone():
            raise ProfileError("They already have that badge.", 409)
        conn.execute("INSERT INTO badge_awards (user_id, code, awarded_by, reason, awarded_on) "
                     "VALUES (?,?,?,?,?)", (user_id, code, approver_id, reason, today))
        conn.execute("INSERT INTO xp_events (user_id, source, source_key, title, points, "
                     "confirmed_by, awarded_on) VALUES (?,'badge',?,?,?,?,?)",
                     (user_id, f"badge:{code}", spec["name"], cfg["badge_xp"], approver_id, today))


# ── XP log, voiding, rank ─────────────────────────────────────────────

def xp_log(user_id: str) -> list:
    keys = ("id", "source", "title", "points", "awarded_on", "confirmed_by", "voided_reason")
    return [dict(zip(keys, r)) for r in _query(
        f"SELECT {', '.join(keys)} FROM xp_events WHERE user_id=? ORDER BY id DESC", (user_id,))]


def void_xp(approver_id: str, event_id: int, reason: str) -> None:
    with _write() as conn:
        row = conn.execute("SELECT user_id, voided_by FROM xp_events WHERE id=?",
                           (event_id,)).fetchone()
        if not row:
            raise ProfileError("No such XP entry.", 404)
        _require_approver(approver_id, row[0])
        if row[1]:
            raise ProfileError("That entry is already voided.", 409)
        conn.execute("UPDATE xp_events SET voided_by=?, voided_reason=?, voided_at=datetime('now') "
                     "WHERE id=?", (approver_id, _required_reason(reason), event_id))


def month_rank(user_id: str, today: str) -> int | None:
    people = active_people()
    scores = {u: xp for u, xp in _query(
        "SELECT user_id, SUM(points) FROM xp_events WHERE voided_by IS NULL "
        "AND substr(awarded_on,1,7)=? GROUP BY user_id", (today[:7],)) if u in people}
    mine = scores.get(user_id, 0)
    return 1 + sum(1 for xp in scores.values() if xp > mine) if mine > 0 else None


# ── rewards ───────────────────────────────────────────────────────────

def rewards(user_id: str, cfg: dict) -> list:
    level = level_for(total_xp(user_id), cfg)["level"]
    claims = dict(_query("SELECT level, decision FROM reward_claims WHERE user_id=?", (user_id,)))
    out = []
    for r in cfg["rewards"]:
        if r["level"] in claims:
            state = claims[r["level"]]
        elif r["status"] != "confirmed":
            state = "proposed"
        else:
            state = "eligible" if level >= r["level"] else "locked"
        out.append({**r, "state": state})
    return out


def decide_reward(approver_id: str, user_id: str, level: int, approve: bool, today: str) -> None:
    """Records the founders' decision. It never pays money or adds leave."""
    _require_approver(approver_id, user_id)
    person = active_people().get(user_id)
    if not person:
        raise ProfileError("No such teammate.", 404)
    reward = next((r for r in rewards(user_id, load_config()) if r["level"] == level), None)
    if not reward or reward["state"] != "eligible":
        raise ProfileError("That reward isn't waiting for a decision.", 409)
    decision = "approved" if approve else "declined"
    with _write() as conn:
        if conn.execute("SELECT 1 FROM reward_claims WHERE user_id=? AND level=?",
                        (user_id, level)).fetchone():
            raise ProfileError("That reward was already decided.", 409)
        conn.execute("INSERT INTO reward_claims (user_id, level, title, decision, decided_by, decided_on) "
                     "VALUES (?,?,?,?,?,?)",
                     (user_id, level, reward["title"], decision, approver_id, today))
    try:
        import wa_outbox
        by = active_people().get(approver_id, {}).get("name", "A founder")
        wa_outbox.enqueue(
            wa_outbox.wa_jid(person["whatsapp"]),
            f"*Reward {decision}*\n{reward['title']} (level {level})\nDecided by {by}.")
    except Exception:
        logger.exception("profile: reward message not queued")


# ── profile settings: quote and photo ─────────────────────────────────

MAX_QUOTE = 80
MAX_PHOTO_BYTES = 3 * 1024 * 1024
_MAX_PHOTO_PIXELS = 25_000_000
_PHOTO_URL = "/uploads/profile/"


def get_settings(user_id: str) -> dict:
    row = _query("SELECT quote, photo FROM profile_settings WHERE user_id=?", (user_id,))
    return {"quote": row[0][0] or "", "photo": row[0][1] or ""} if row else {"quote": "", "photo": ""}


def _save_setting(user_id: str, column: str, value: str) -> None:
    with _write() as conn:
        conn.execute(f"INSERT INTO profile_settings (user_id, {column}) VALUES (?,?) "
                     f"ON CONFLICT(user_id) DO UPDATE SET {column}=excluded.{column}",
                     (user_id, value))


def set_quote(user_id: str, text) -> str:
    quote = " ".join(str(text or "").split())[:MAX_QUOTE].strip()
    _save_setting(user_id, "quote", quote)
    return quote


def save_photo(user_id: str, raw: bytes, upload_dir: Path) -> str:
    """Re-encodes whatever was sent as a small JPEG, which drops metadata
    (including location) and anything that is not really an image."""
    if len(raw) > MAX_PHOTO_BYTES:
        raise ProfileError("That photo is over 3 MB.", 413)
    bad = ProfileError("Use a JPG, PNG or WebP photo.", 400)
    try:
        with Image.open(io.BytesIO(raw)) as im:
            # MPO is the multi-picture JPEG many phone cameras save.
            if im.format not in ("JPEG", "MPO", "PNG", "WEBP"):
                raise bad
            if im.width * im.height > _MAX_PHOTO_PIXELS:
                raise ProfileError("That photo's dimensions are too large.", 400)
            picture = ImageOps.exif_transpose(im).convert("RGB")
    except ProfileError:
        raise
    except Exception:
        raise bad
    picture.thumbnail((800, 800))
    folder = Path(upload_dir) / "profile"
    folder.mkdir(parents=True, exist_ok=True)
    name = f"{user_id}_{secrets.token_hex(12)}.jpg"
    picture.save(folder / name, "JPEG", quality=85)
    old = get_settings(user_id)["photo"]
    _save_setting(user_id, "photo", _PHOTO_URL + name)
    if old.startswith(_PHOTO_URL):
        (folder / Path(old).name).unlink(missing_ok=True)
    return _PHOTO_URL + name
