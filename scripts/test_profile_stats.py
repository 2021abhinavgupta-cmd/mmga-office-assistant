"""profile_stats: read-only numbers from standup and attendance data.
Temp DB only, never logs/app.db."""
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

fd, tmp_path = tempfile.mkstemp(suffix=".db")
os.close(fd)

import db  # noqa: E402
db.DB_PATH = tmp_path
db.init_db()

import profile_stats as ps  # noqa: E402

TODAY = "2026-12-14"  # a Monday


def run(sql, args=()):
    conn = db.get_connection()
    with conn:
        conn.execute(sql, args)
    conn.close()


def task(uid, date, title, status="pending", carried=None, blocker=None, due=None):
    run("INSERT INTO standup_tasks (user_id, date, title, status, carried_from, blocker, due_date) "
        "VALUES (?,?,?,?,?,?,?)", (uid, date, title, status, carried, blocker, due))


def checkin(uid, date):
    run("INSERT INTO daily_attendance (user_id, date, checkin_time) VALUES (?,?,'10:30:00')", (uid, date))


task("emp003", "2026-12-09", "Task A", due="2026-12-11")
task("emp003", "2026-12-10", "Task A", carried="2026-12-09", due="2026-12-11")
task("emp003", "2026-12-11", "Task A", "done", carried="2026-12-09", due="2026-12-11")
task("emp003", "2026-12-11", "Task B", "done")
task("emp003", "2026-12-11", "Task C", blocker="waiting on client")
task("emp003", "2026-12-11", "Task D", "deleted")
task("emp003", "2026-12-11", "Task E", "delegated")
for d in ("2026-12-09", "2026-12-10", "2026-12-11"):
    checkin("emp003", d)

assert ps.stats("emp900", TODAY) == {"missions": 0, "on_time_pct": None, "streak": 0,
    "month": {"done": 0, "total": 0, "in_progress": 0, "pending": 0, "pct": 0}}
s = ps.stats("emp003", TODAY)
assert s["missions"] == 2 and s["on_time_pct"] == 100 and s["streak"] == 3, s
assert s["month"] == {"done": 2, "total": 3, "in_progress": 0, "pending": 1, "pct": 67}, s
assert len([t for t in ps.load_tasks("emp003") if t["status"] == "done"]) == 2
assert ps.stats("emp003", "2027-01-01")["month"]["pct"] == 0
assert ps.auto_badges("emp900", TODAY)["finisher"] == {"earned": False, "current": 0, "target": 100}
assert ps.auto_badges("emp900", TODAY)["no_loose_ends"] == {"earned": False, "current": 0, "target": 30}

# Speed Demon counts only tasks finished before the due date.
assert ps.auto_badges("emp003", TODAY)["speed_demon"]["current"] == 0
task("emp003", "2026-12-11", "Early one", "done", due="2026-12-20")
assert ps.auto_badges("emp003", TODAY)["speed_demon"]["current"] == 1

# A pending task past its due date breaks No Loose Ends from that day.
task("emp005", "2026-12-12", "Late", due="2026-12-01")
checkin("emp005", "2026-12-01")
assert ps.auto_badges("emp005", TODAY)["no_loose_ends"]["current"] == 2

# A holiday and an approved leave day do not break the streak.
for d in ("2026-12-07", "2026-12-10", "2026-12-11"):
    checkin("emp006", d)
assert ps.stats("emp006", TODAY)["streak"] == 2  # 12-09 is an ordinary missed day
run("INSERT INTO office_calendar (kind, title, start_date, end_date) VALUES ('holiday','H','2026-12-09','2026-12-09')")
run("INSERT INTO employee_leave (user_id, start_date, end_date, status, leave_type) "
    "VALUES ('emp006','2026-12-08','2026-12-08','approved','full')")
assert ps.stats("emp006", TODAY)["streak"] == 3
# A check-in on a skipped day adds nothing.
checkin("emp006", "2026-12-13")
assert ps.stats("emp006", TODAY)["streak"] == 3

# A social-media task ticked on standup is saved as need_for_approval: the work is finished.
task("emp007", "2026-12-11", "[Reel] festive", "need_for_approval", due="2026-12-11")
s = ps.stats("emp007", TODAY)
assert s["missions"] == 1 and s["on_time_pct"] == 100 and s["month"]["done"] == 1, s
assert ps.load_tasks("emp007")[0]["status"] == "done"
print("OK")
