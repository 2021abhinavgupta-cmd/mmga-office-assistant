"""profile_store: finished standup tasks earn XP by themselves; long ones are boss tasks.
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
    {"id": "emp001", "name": "Vidit"}, {"id": "emp002", "name": "Nupur"},
    {"id": "emp003", "name": "Abhinav"}, {"id": "emp004", "name": "Kshitij"},
    {"id": "emp010", "name": "Sid", "status": "left"},
    {"id": "emp020", "name": "Sam"}, {"id": "emp021", "name": "Sam"},
]
utils._load_employees = lambda: {"employees": ROSTER}

import profile_stats  # noqa: E402
import profile_store as store  # noqa: E402

CFG = json.loads(store.CONFIG_PATH.read_text(encoding="utf-8"))
CFG["launch_date"] = "2026-12-01"
cfg_path = store.Path(tempfile.mkdtemp()) / "profile.json"


def write_cfg(**changes):
    CFG.update(changes)
    cfg_path.write_text(json.dumps(CFG), encoding="utf-8")


write_cfg()
store.CONFIG_PATH = cfg_path
TODAY = "2026-12-10"


def run(sql, args=()):
    conn = db.get_connection()
    with conn:
        cur = conn.execute(sql, args)
    conn.close()
    return cur.lastrowid


def task(uid, title, frm, status="done", date="2026-12-09", carried=None):
    return run("INSERT INTO standup_tasks (user_id, date, title, status, carried_from, delegated_from) "
               "VALUES (?,?,?,?,?,?)", (uid, date, title, status, carried, frm))


def key(uid, title):
    return next(t["key"] for t in profile_stats.load_tasks(uid) if t["title"] == title)


def xp(uid):
    return store.total_xp(uid)


def paid(uid):
    return [(r[0], r[1]) for r in db.get_connection().execute(
        "SELECT title, points FROM xp_events WHERE user_id=? ORDER BY id", (uid,))]


# a finished task pays by itself, whoever added it, and only once
task("emp003", "Landing page", "Nupur")
task("emp003", "Own idea", "")
assert store.sync("emp003", TODAY) == 2 and xp("emp003") == 200, xp("emp003")
assert store.sync("emp003", TODAY) == 0 and xp("emp003") == 200       # no double pay

# not finished, deleted, delegated and left-employee work pays nothing
task("emp003", "Still going", "Nupur", status="pending")
task("emp003", "Dropped", "Nupur", status="deleted")
assert store.sync("emp003", TODAY) == 0 and xp("emp003") == 200
assert store.sync("emp010", TODAY) == 0                                  # left employee

# social tasks ticked on standup count as finished
task("emp002", "Reel", "", status="need_for_approval")
assert store.sync("emp002", TODAY) == 1 and xp("emp002") == 100

# daily cap: three paid, the rest recorded at 0 and never paid later
for i in range(5):
    task("emp020", f"cap {i}", "", date="2026-12-08")
store.sync("emp020", TODAY)
assert sorted(p for _, p in paid("emp020")) == [0, 0, 100, 100, 100], paid("emp020")
store.sync("emp020", TODAY)
assert xp("emp020") == 300

# nothing before launch, nothing in the future
task("emp021", "before launch", "", date="2026-11-20")
task("emp021", "tomorrow", "", date="2026-12-11")
assert store.sync("emp021", TODAY) == 0 and xp("emp021") == 0

# boss task: open 3+ working days (Mon 7 Dec -> Thu 10 Dec = 3), pays more, one a day
for d in ("2026-12-07", "2026-12-08", "2026-12-09"):
    task("emp004", "Brand book", "", status="pending", date=d, carried="2026-12-07" if d != "2026-12-07" else None)
task("emp004", "Brand book", "", status="pending", date="2026-12-10", carried="2026-12-07")
assert [(b["title"], b["days"]) for b in store.open_bosses("emp004", TODAY)] == [("Brand book", 3)]
conn = db.get_connection()
with conn:
    conn.execute("UPDATE standup_tasks SET status='done' WHERE user_id='emp004' AND date=?", (TODAY,))
conn.close()
store.sync("emp004", TODAY)
assert xp("emp004") == 250 and paid("emp004") == [("Brand book", 250)], paid("emp004")
assert store.open_bosses("emp004", TODAY) == []                         # finished, no longer open

# a second boss the same day pays the normal rate, not another boss prize
for t in ("Deck A", "Deck B"):
    for d, c in (("2026-12-07", None), ("2026-12-08", "2026-12-07"), ("2026-12-10", "2026-12-07")):
        task("emp001", t, "", status="done" if d == "2026-12-10" else "pending", date=d, carried=c)
store.sync("emp001", TODAY)
assert sorted(p for _, p in paid("emp001")) == [100, 250], paid("emp001")

# a short task is never a boss
task("emp002", "Quick", "", date="2026-12-10")
store.sync("emp002", TODAY)
assert ("Quick", 100) in paid("emp002")

# voided XP stays voided after another sync
conn = db.get_connection()
eid = conn.execute("SELECT id FROM xp_events WHERE user_id='emp003' LIMIT 1").fetchone()[0]
conn.close()
store.void_xp("emp001", eid, "not real")
store.sync("emp003", TODAY)
assert xp("emp003") == 100

# sync_all is throttled, force overrides
task("emp003", "Later", "")
store._last_sync_all = 0.0
store.sync_all(TODAY)
assert xp("emp003") == 200
task("emp003", "Later 2", "")
store.sync_all(TODAY)
assert xp("emp003") == 200                                               # inside 30 s window
store.sync_all(TODAY, force=True)
assert xp("emp003") == 300

print("OK")
