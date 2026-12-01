"""Badges, voiding, monthly rank and founder-approved rewards.
Temp DB and temp config only."""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

fd, tmp_path = tempfile.mkstemp(suffix=".db")
os.close(fd)

import db  # noqa: E402
db.DB_PATH = tmp_path
db.init_db()

import utils  # noqa: E402

ROSTER = [
    {"id": "emp001", "name": "Vidit", "whatsapp": "+91 90000 00001"},
    {"id": "emp002", "name": "Nupur", "whatsapp": "+91 90000 00002"},
    {"id": "emp003", "name": "Abhinav", "whatsapp": "+91 90000 00003"},
    {"id": "emp004", "name": "Kshitij", "whatsapp": "+91 90000 00004"},
    {"id": "emp006", "name": "Lakshmi", "whatsapp": "+91 90000 00006"},
]
utils._load_employees = lambda: {"employees": ROSTER}

import profile_store as store  # noqa: E402

CFG = json.loads(store.CONFIG_PATH.read_text(encoding="utf-8"))
CFG["launch_date"] = "2026-12-01"
cfg_path = store.Path(tempfile.mkdtemp()) / "profile.json"
cfg_path.write_text(json.dumps(CFG), encoding="utf-8")
store.CONFIG_PATH = cfg_path
TODAY = "2026-12-10"


def run(sql, args=()):
    conn = db.get_connection()
    with conn:
        conn.execute(sql, args)
    conn.close()


def count(table):
    conn = db.get_connection()
    try:
        return conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    except Exception:
        return 0
    finally:
        conn.close()


def refused(status, fn, *args):
    try:
        fn(*args)
    except store.ProfileError as e:
        assert e.status == status, (e.status, status, str(e))
        return
    raise AssertionError(f"expected ProfileError {status} from {fn.__name__}{args}")


def badge(uid, code):
    return next(b for b in store.badges(uid, TODAY) if b["code"] == code)


def grant(uid, points, key, when="2026-12-05"):
    store.total_xp(uid)  # makes sure the tables exist
    run("INSERT INTO xp_events (user_id, source, source_key, points, confirmed_by, awarded_on) "
        "VALUES (?,'task',?,?,'emp002',?)", (uid, key, points, when))


# ── awarded badges ────────────────────────────────────────────────────
refused(403, store.award_badge, "emp002", "emp003", "the_clutch", "saved it", TODAY)
refused(403, store.award_badge, "emp001", "emp001", "the_clutch", "saved it", TODAY)
refused(400, store.award_badge, "emp001", "emp003", "finisher", "saved it", TODAY)
refused(400, store.award_badge, "emp001", "emp003", "the_clutch", "   ", TODAY)
refused(404, store.award_badge, "emp001", "emp999", "the_clutch", "saved it", TODAY)
assert store.total_xp("emp003") == 0
store.award_badge("emp001", "emp003", "the_clutch", "Saved the launch", TODAY)
assert store.total_xp("emp003") == 500
refused(409, store.award_badge, "emp004", "emp003", "the_clutch", "again", TODAY)
b = badge("emp003", "the_clutch")
assert b["earned"] and b["reason"] == "Saved the launch" and b["earned_on"] == TODAY

# ── automatic badges stay earned ──────────────────────────────────────
for i in range(5):
    run("INSERT INTO standup_tasks (user_id, date, title, status, due_date) "
        "VALUES ('emp006','2026-12-09',?, 'done','2026-12-20')", (f"early {i}",))
assert badge("emp006", "speed_demon")["earned"]
run("DELETE FROM standup_tasks WHERE user_id='emp006'")
assert badge("emp006", "speed_demon")["earned"]
assert store.total_xp("emp006") == 0
assert len(store.badges("emp006", TODAY)) == 5

# ── voiding ───────────────────────────────────────────────────────────
event = store.xp_log("emp003")[0]
refused(403, store.void_xp, "emp002", event["id"], "no")
refused(400, store.void_xp, "emp001", event["id"], "")
grant("emp001", 100, "own-of-vidit")
refused(403, store.void_xp, "emp001", store.xp_log("emp001")[0]["id"], "mine")
store.void_xp("emp004", event["id"], "Awarded by mistake")
assert store.total_xp("emp003") == 0
assert store.xp_log("emp003")[0]["voided_reason"] == "Awarded by mistake"
assert badge("emp003", "the_clutch")["earned"]
refused(409, store.void_xp, "emp004", event["id"], "twice")

# a voided task cannot be confirmed again
run("INSERT INTO standup_tasks (user_id, date, title, status, delegated_from) "
    "VALUES ('emp003','2026-12-09','Voided job','done','Nupur')")
vkey = store.confirm_queue("emp002", TODAY)[0]["task_key"]
store.confirm("emp002", "emp003", vkey, TODAY)
store.void_xp("emp001", next(e for e in store.xp_log("emp003") if e["title"] == "Voided job")["id"], "x")
refused(409, store.confirm, "emp002", "emp003", vkey, TODAY)

# ── monthly rank, ties shared ─────────────────────────────────────────
run("DELETE FROM xp_events")
grant("emp002", 300, "a")
grant("emp003", 300, "b")
grant("emp006", 100, "c")
grant("emp004", 900, "old", when="2026-11-20")
assert [store.month_rank(u, TODAY) for u in ("emp002", "emp003", "emp006", "emp004")] == [1, 1, 3, None]

# ── rewards ───────────────────────────────────────────────────────────
grant("emp003", 99999, "big")
cfg = store.load_config()
assert [r["state"] for r in store.rewards("emp003", cfg)] == ["proposed"] * 3
refused(409, store.decide_reward, "emp001", "emp003", 6, True, TODAY)
cfg["rewards"][0]["status"] = "confirmed"
cfg_path.write_text(json.dumps(cfg), encoding="utf-8")
assert store.rewards("emp003", store.load_config())[0]["state"] == "eligible"
assert store.rewards("emp006", store.load_config())[0]["state"] == "locked"
refused(409, store.decide_reward, "emp001", "emp006", 6, True, TODAY)
refused(403, store.decide_reward, "emp002", "emp003", 6, True, TODAY)
grant("emp001", 99999, "vidit-big")
refused(403, store.decide_reward, "emp001", "emp001", 6, True, TODAY)
before = (count("comp_off_ledger"), count("employee_leave"), count("whatsapp_outbox"))
store.decide_reward("emp001", "emp003", 6, True, TODAY)
assert store.rewards("emp003", store.load_config())[0]["state"] == "approved"
refused(409, store.decide_reward, "emp004", "emp003", 6, False, TODAY)
assert (count("comp_off_ledger"), count("employee_leave")) == before[:2]
assert count("whatsapp_outbox") == before[2] + 1
print("OK")
