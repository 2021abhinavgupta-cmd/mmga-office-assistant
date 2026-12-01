"""profile_store: XP exists only when a second person confirms the work.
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


def refused(status, fn, *args):
    try:
        fn(*args)
    except store.ProfileError as e:
        assert e.status == status, (e.status, status, str(e))
        return
    raise AssertionError(f"expected ProfileError {status} from {fn.__name__}{args}")


def queue(viewer):
    return {(i["user_id"], i["title"]) for i in store.confirm_queue(viewer, TODAY)}


# who may confirm
row = task("emp003", "Landing page", "Nupur")
k = key("emp003", "Landing page")
assert queue("emp002") == {("emp003", "Landing page")}
assert queue("emp003") == set() and ("emp003", "Landing page") in queue("emp001")
refused(403, store.confirm, "emp003", "emp003", k, TODAY)
refused(403, store.confirm, "emp020", "emp003", k, TODAY)
assert store.confirm("emp002", "emp003", k, TODAY) == {"points": 100}
assert store.total_xp("emp003") == 100
task("emp002", "Deck", "Abhinav")
assert store.confirm("emp004", "emp002", key("emp002", "Deck"), TODAY) == {"points": 100}

# never twice: again, after another daily copy, after a rename
refused(409, store.confirm, "emp002", "emp003", k, TODAY)
task("emp003", "Landing page", "Nupur", date="2026-12-10", carried="2026-12-09")
refused(409, store.confirm, "emp002", "emp003", k, TODAY)
run("UPDATE standup_tasks SET title='Landing page v2' WHERE id=?", (row,))
refused(409, store.confirm, "emp002", "emp003", key("emp003", "Landing page v2"), TODAY)
assert store.total_xp("emp003") == 100 and queue("emp001") == set()

# un-ticked before confirmation
r2 = task("emp003", "Banner", "Nupur")
k2 = key("emp003", "Banner")
run("UPDATE standup_tasks SET status='pending' WHERE id=?", (r2,))
refused(409, store.confirm, "emp002", "emp003", k2, TODAY)

# assigner must be exactly one other active person
for title, frm in (("own", "Abhinav"), ("left", "Sid"), ("ghost", "Nobody"),
                   ("twins", "Sam"), ("selfadded", "")):
    task("emp003", title, frm)
    refused(409, store.confirm, "emp001", "emp003", key("emp003", title), TODAY)
assert queue("emp001") == set()

# launch date and the 14 day window
task("emp003", "before launch", "Nupur", date="2026-11-30")
refused(409, store.confirm, "emp002", "emp003", key("emp003", "before launch"), TODAY)
task("emp003", "stale", "Nupur", date="2026-12-02")
refused(409, store.confirm, "emp002", "emp003", key("emp003", "stale"), "2026-12-17")
write_cfg(launch_date=None)
refused(409, store.confirm, "emp002", "emp003", key("emp003", "stale"), TODAY)
assert queue("emp001") == set()
write_cfg(launch_date="2026-12-01")

# daily cap: three paying tasks per person per task day
points = []
for i in range(4):
    task("emp020", f"cap {i}", "Nupur", date="2026-12-08")
    points.append(store.confirm("emp002", "emp020", key("emp020", f"cap {i}"), TODAY)["points"])
assert points == [100, 100, 100, 0], points

# dismiss is final
task("emp021", "nope", "Nupur")
kd = key("emp021", "nope")
refused(403, store.dismiss, "emp021", "emp021", kd, TODAY)
store.dismiss("emp002", "emp021", kd, TODAY)
assert ("emp021", "nope") not in queue("emp002")
refused(409, store.confirm, "emp002", "emp021", kd, TODAY)

cfg = store.load_config()
assert store.level_for(0, cfg)["level"] == 1 and store.level_for(499, cfg)["level"] == 1
assert store.level_for(500, cfg)["level"] == 2
assert store.level_for(99999, cfg)["next"] is None

# A former employee's name that a current one shares counts for nobody.
ROSTER.append({"id": "emp030", "name": "Ravi", "status": "left"})
ROSTER.append({"id": "emp031", "name": "Ravi"})
task("emp003", "from old Ravi", "Ravi")
refused(409, store.confirm, "emp031", "emp003", key("emp003", "from old Ravi"), TODAY)
assert ("emp003", "from old Ravi") not in queue("emp031")
print("OK")
