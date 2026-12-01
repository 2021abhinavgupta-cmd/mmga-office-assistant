"""
My Profile game layer: a weekly team raid, kudos, an activity feed, titles
and frames, and the week strip.

Nothing in here creates XP. XP still exists only when a second person
confirms work (profile_store). Everything here is read from, or built on,
what that module and attendance already record, plus two small tables:
profile_kudos and profile_titles.

Privacy: a colleague sees only what the page already shows them (photo,
name, role, line, level, earned badges). Raid totals and kudos are team
facts. A person's own hit count and their received kudos are shown to them
only.
"""
from __future__ import annotations

from contextlib import contextmanager
from datetime import date, timedelta

from db import get_connection
import leave_store
import profile_stats
import profile_store as store

KUDOS_TAGS = ("Great work", "Saved me", "Fast", "Creative", "Helpful")
KUDOS_PER_DAY = 3
RAID_PER_PERSON = 3          # confirmed tasks per active person to beat the boss in a week
BOSSES = (
    ("Deadline Dragon", "Breathes fire on anything due Friday."),
    ("Scope Creep", "Grows a little every time nobody is looking."),
    ("Revision Golem", "Rebuilds itself after every round of feedback."),
    ("Bug Hydra", "Cut one head off and two more appear."),
    ("Feedback Kraken", "Eight arms, all with one more small change."),
    ("Meeting Wraith", "Could have been an email."),
)
FRAMES = ((7, "gold"), (5, "silver"), (3, "bronze"), (1, "plain"))

_DDL = (
    """CREATE TABLE IF NOT EXISTS profile_kudos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        from_id TEXT NOT NULL, to_id TEXT NOT NULL, tag TEXT NOT NULL, given_on TEXT NOT NULL,
        UNIQUE(from_id, to_id, given_on))""",
    """CREATE TABLE IF NOT EXISTS profile_titles (
        user_id TEXT PRIMARY KEY, title TEXT NOT NULL DEFAULT '')""",
)


def _conn():
    conn = get_connection()
    for ddl in _DDL:
        conn.execute(ddl)
    conn.commit()
    return conn


@contextmanager
def _write():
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


def week_bounds(today: str) -> tuple:
    d = date.fromisoformat(today)
    monday = d - timedelta(days=d.weekday())
    return monday.isoformat(), (monday + timedelta(days=6)).isoformat()


# ── team raid ─────────────────────────────────────────────────────────

def _hits(start: str, end: str, people: dict) -> dict:
    """Confirmed tasks per person in a date range. Badge XP is not a hit."""
    rows = _query("SELECT user_id, COUNT(*) FROM xp_events WHERE source='task' AND points>0 "
                  "AND voided_by IS NULL AND awarded_on BETWEEN ? AND ? GROUP BY user_id", (start, end))
    return {u: n for u, n in rows if u in people}


def raid(today: str, uid: str) -> dict:
    people = store.active_people()
    target = max(1, RAID_PER_PERSON * len(people))
    start, end = week_bounds(today)
    by_person = _hits(start, end, people)
    total = sum(by_person.values())
    monday = date.fromisoformat(start)
    name, blurb = BOSSES[monday.isocalendar()[1] % len(BOSSES)]
    history = []
    for back in (1, 2, 3, 4):
        s = monday - timedelta(days=7 * back)
        n = sum(_hits(s.isoformat(), (s + timedelta(days=6)).isoformat(), people).values())
        history.append({"week_start": s.isoformat(), "boss": BOSSES[s.isocalendar()[1] % len(BOSSES)][0],
                        "hits": n, "target": target, "defeated": n >= target})
    return {"boss": name, "blurb": blurb, "target": target, "hits": min(total, target),
            "total_hits": total, "defeated": total >= target, "mine": by_person.get(uid, 0),
            "days_left": (date.fromisoformat(end) - date.fromisoformat(today)).days,
            "week_start": start, "history": history}


# ── kudos ─────────────────────────────────────────────────────────────

def give_kudos(from_id: str, to_id: str, tag: str, today: str) -> dict:
    people = store.active_people()
    if to_id not in people:
        raise store.ProfileError("No such teammate.", 404)
    if to_id == from_id:
        raise store.ProfileError("Kudos are for teammates, not yourself.", 400)
    if tag not in KUDOS_TAGS:
        raise store.ProfileError("Pick one of the kudos on the list.", 400)
    with _write() as conn:
        used = conn.execute("SELECT COUNT(*) FROM profile_kudos WHERE from_id=? AND given_on=?",
                            (from_id, today)).fetchone()[0]
        if used >= KUDOS_PER_DAY:
            raise store.ProfileError(f"You have used your {KUDOS_PER_DAY} kudos for today.", 429)
        if conn.execute("SELECT 1 FROM profile_kudos WHERE from_id=? AND to_id=? AND given_on=?",
                        (from_id, to_id, today)).fetchone():
            raise store.ProfileError("You already gave them kudos today.", 409)
        conn.execute("INSERT INTO profile_kudos (from_id, to_id, tag, given_on) VALUES (?,?,?,?)",
                     (from_id, to_id, tag, today))
    return {"left": KUDOS_PER_DAY - used - 1}


def kudos_left(uid: str, today: str) -> int:
    used = _query("SELECT COUNT(*) FROM profile_kudos WHERE from_id=? AND given_on=?", (uid, today))[0][0]
    return max(0, KUDOS_PER_DAY - used)


def kudos_week(user_id: str, today: str) -> int:
    start, end = week_bounds(today)
    return _query("SELECT COUNT(*) FROM profile_kudos WHERE to_id=? AND given_on BETWEEN ? AND ?",
                  (user_id, start, end))[0][0]


def kudos_received(user_id: str, people: dict, limit: int = 8) -> list:
    return [{"from": people.get(f, {}).get("name", f), "tag": t, "date": d}
            for f, t, d in _query("SELECT from_id, tag, given_on FROM profile_kudos WHERE to_id=? "
                                  "ORDER BY id DESC LIMIT ?", (user_id, limit))]


# ── activity feed ─────────────────────────────────────────────────────

def feed(today: str, limit: int = 14) -> list:
    people, cfg = store.active_people(), store.load_config()
    events = []                                   # (date, order, kind, text)
    for _id, f, t, tag, d in _query(
            "SELECT id, from_id, to_id, tag, given_on FROM profile_kudos ORDER BY id DESC LIMIT 40"):
        if f in people and t in people:
            events.append((d, 3, "kudos", f"{people[f]['name']} gave kudos to {people[t]['name']}: {tag}"))
    names = {b["code"]: b["name"] for b in cfg["badges"]}
    for u, code, d in _query("SELECT user_id, code, awarded_on FROM badge_awards ORDER BY rowid DESC LIMIT 40"):
        if u in people and code in names:
            events.append((d, 2, "badge", f"{people[u]['name']} earned {names[code]}"))
    levels = sorted(cfg["levels"], key=lambda lv: lv["xp"])
    running = {}
    for u, pts, d in _query("SELECT user_id, points, awarded_on FROM xp_events WHERE voided_by IS NULL "
                            "ORDER BY awarded_on, id"):
        before = running.get(u, 0)
        running[u] = before + pts
        crossed = [lv for lv in levels if before < lv["xp"] <= running[u]]
        if crossed and u in people:
            events.append((d, 1, "level",
                           f"{people[u]['name']} reached level {crossed[-1]['level']}, {crossed[-1]['name']}"))
    r = raid(today, "")
    if r["defeated"]:
        events.append((today, 4, "raid", f"The team beat {r['boss']} this week"))
    events.sort(key=lambda e: (e[0], e[1]), reverse=True)
    return [{"date": d, "kind": k, "text": t} for d, _, k, t in events[:limit]]


# ── titles and frames ─────────────────────────────────────────────────

def frame_for(level: int) -> str:
    return next(name for minimum, name in FRAMES if level >= minimum)


def unlocked_titles(level: int, badge_list: list) -> list:
    cfg = store.load_config()
    titles = [lv["name"] for lv in sorted(cfg["levels"], key=lambda lv: lv["xp"]) if lv["level"] <= level]
    return titles + [b["name"] for b in badge_list if b.get("earned")]


def get_title(user_id: str, unlocked: list) -> str:
    row = _query("SELECT title FROM profile_titles WHERE user_id=?", (user_id,))
    return row[0][0] if row and row[0][0] in unlocked else ""


def set_title(user_id: str, title, unlocked: list) -> str:
    title = " ".join(str(title or "").split())
    if title and title not in unlocked:
        raise store.ProfileError("You have not unlocked that title yet.", 400)
    with _write() as conn:
        conn.execute("INSERT INTO profile_titles (user_id, title) VALUES (?,?) "
                     "ON CONFLICT(user_id) DO UPDATE SET title=excluded.title", (user_id, title))
    return title


# ── week strip ────────────────────────────────────────────────────────

def week_strip(user_id: str, today: str) -> list:
    start, _ = week_bounds(today)
    monday = date.fromisoformat(start)
    present = profile_stats._checkin_days(user_id)
    holidays = profile_stats._holidays()
    out = []
    for i in range(5):
        d = (monday + timedelta(days=i)).isoformat()
        if any(s <= d <= e for s, e in holidays):
            state = "off"
        elif leave_store.is_on_leave(user_id, d):
            state = "leave"
        elif d in present:
            state = "in"
        elif d > today:
            state = "later"
        elif d == today:
            state = "today"
        else:
            state = "missed"
        out.append({"date": d, "day": ("Mon", "Tue", "Wed", "Thu", "Fri")[i], "state": state})
    return out


# ── one payload for the page ──────────────────────────────────────────

def game(uid: str, target: str, view: str, today: str) -> dict:
    cfg = store.load_config()
    level = store.level_for(store.total_xp(target), cfg)
    unlocked = unlocked_titles(level["level"], store.badges(target, today))
    out = {"raid": raid(today, uid), "feed": feed(today), "frame": frame_for(level["level"]),
           "title": get_title(target, unlocked), "kudos_week": kudos_week(target, today),
           "kudos_tags": list(KUDOS_TAGS), "kudos_left": kudos_left(uid, today) if target != uid else 0}
    if view != "public":
        out["week"] = week_strip(target, today)
    if view == "own":
        out["titles"] = unlocked
        out["kudos_received"] = kudos_received(target, store.active_people())
    return out
