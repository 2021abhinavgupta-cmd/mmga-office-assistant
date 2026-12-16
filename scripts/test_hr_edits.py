"""Noorish (HR) fixes anyone's day from the Calendar: times, leave on their behalf,
outside office work, work from home, excusing a late mark and removing an entry.
Only Noorish may; every change is logged, the person is told, and the calendar,
leave balance, late rule and overtime follow."""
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
import wa_outbox  # noqa: E402
import leave_store  # noqa: E402
import late_rule  # noqa: E402
import hr_edits  # noqa: E402


def person(uid, name):
    return {"id": uid, "name": name, "status": "active", "whatsapp": "+9100000000" + uid[-2:]}


ROSTER = {"employees": [person("emp001", "Vidit"), person("emp002", "Nupur"), person("emp009", "Noorish")]}
utils._load_employees = lambda: ROSTER
SENT = []
wa_outbox.enqueue = lambda jid, text, *a, **k: SENT.append((jid, text)) or True
hr_edits._today = lambda: "2026-12-16"
fails = []


def check(name, cond):
    print(("ok   " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)


def refused(name, *args):
    try:
        hr_edits.apply_edit(*args)
    except (ValueError, PermissionError):
        check(name, True)
    else:
        check(name, False)


def one(sql, params=()):
    conn = db.get_connection()
    try:
        return conn.execute(sql, params).fetchone()
    finally:
        conn.close()


def q(sql, params=()):
    conn = db.get_connection()
    with conn:
        conn.execute(sql, params)
    conn.close()


def cal(day, uid="emp002"):
    return leave_store.calendar_days(uid, int(day[:4]), int(day[5:7]))[day]


def used(uid="emp002"):
    return leave_store.get_balance(uid, on_date="2026-12-16")["used"]


def edit(action, day, data=None, user="emp002", editor="emp009"):
    return hr_edits.apply_edit(editor, user, day, action, data or {}, reason="told me")


# only Noorish
refused("founder cannot edit", "emp001", "emp002", "2026-12-15", "office_work", {})
refused("person cannot edit self", "emp002", "emp002", "2026-12-15", "office_work", {})
refused("unknown person", "emp009", "emp999", "2026-12-15", "office_work", {})
refused("bad date", "emp009", "emp002", "2026-13-40", "office_work", {})
refused("unknown action", "emp009", "emp002", "2026-12-15", "promote", {})

# fix times: 12:20 arrival is a half day, corrected to 10:30 it is a full day
q("INSERT INTO daily_attendance (user_id,date,checkin_time,checkout_time) VALUES (?,?,?,?)",
  ("emp002", "2026-12-15", "12:20:00", "19:40:00"))
check("late before fix", "2026-12-15" in late_rule.half_days("emp002", "2026-12"))
edit("times", "2026-12-15", {"checkin": "10:30", "checkout": "20:30"})
check("times saved", tuple(one("SELECT checkin_time, checkout_time FROM daily_attendance WHERE user_id='emp002' AND date='2026-12-15'")) == ("10:30:00", "20:30:00"))
check("late penalty gone", not late_rule.half_days("emp002", "2026-12") and cal("2026-12-15")["status"] == "full")
check("overtime follows new times", one("SELECT ot_hours FROM overtime_ledger WHERE user_id='emp002' AND date='2026-12-15'")[0] == 1.0)
check("person told", bool(SENT) and "2026-12-15" in SENT[-1][1])
log = one("SELECT action, old_value, new_value, reason, editor FROM hr_edit_log ORDER BY id DESC")
check("logged old and new", log[0] == "times" and "12:20" in log[1] and "10:30" in log[2] and log[3] == "told me" and log[4] == "emp009")
refused("out before in", "emp009", "emp002", "2026-12-15", "times", {"checkin": "19:00", "checkout": "10:00"})
refused("future times", "emp009", "emp002", "2026-12-18", "times", {"checkin": "10:00"})
edit("times", "2026-12-14", {"checkin": "10:00"})
check("missing row created", one("SELECT checkin_time FROM daily_attendance WHERE user_id='emp002' AND date='2026-12-14'")[0] == "10:00:00")

# leave on behalf: approved straight away and charged
before = used()
edit("leave", "2026-12-11", {"leave_type": "full"})
check("leave approved on calendar", cal("2026-12-11")["status"] == "leave_approved")
check("leave charged", used() - before == 1.0)
refused("no double leave", "emp009", "emp002", "2026-12-11", "leave", {"leave_type": "half"})
refused("no weekend leave", "emp009", "emp002", "2026-12-12", "leave", {"leave_type": "full"})
edit("remove", "2026-12-11", {"what": "leave"})
check("leave removed and refunded", cal("2026-12-11")["status"] != "leave_approved" and used() == before)

# removing one day out of a longer leave keeps the other days
q("INSERT INTO employee_leave (user_id,start_date,end_date,status,leave_type) VALUES (?,?,?,?,?)",
  ("emp002", "2026-12-21", "2026-12-23", "approved", "full"))
before = used()
edit("remove", "2026-12-22", {"what": "leave"})
check("middle day removed only", cal("2026-12-21")["status"] == "leave_approved"
      and cal("2026-12-23")["status"] == "leave_approved"
      and cal("2026-12-22")["status"] != "leave_approved" and before - used() == 1.0)

# outside office work: full day, never late, no leave cut
q("INSERT INTO daily_attendance (user_id,date,checkin_time,checkout_time) VALUES (?,?,?,?)",
  ("emp002", "2026-12-10", "14:00:00", "17:00:00"))
edit("office_work", "2026-12-10")
check("office work is a full day", cal("2026-12-10")["status"] == "full" and bool(cal("2026-12-10").get("office_work")))
check("office work not late", "2026-12-10" not in late_rule.late_days("emp002", "2026-12"))
edit("office_work", "2026-12-09")
check("office work without check-in", cal("2026-12-09")["status"] == "full")
edit("remove", "2026-12-10", {"what": "office_work"})
check("office work removed", not cal("2026-12-10").get("office_work"))

# excuse a late arrival without changing the time
edit("excuse_late", "2026-12-10")
check("excused", "2026-12-10" not in late_rule.late_days("emp002", "2026-12"))

# work from home on their behalf, and Noorish editing her own day
edit("wfh", "2026-12-08")
check("wfh shown", cal("2026-12-08").get("wfh") == "approved")
n = len(SENT)
edit("office_work", "2026-12-15", user="emp009")
check("noorish edits her own, no message to herself", cal("2026-12-15", "emp009")["status"] == "full" and len(SENT) == n)

state = hr_edits.day_state("emp002", "2026-12-15")
check("day state for the editor", state["checkin"] == "10:30" and state["checkout"] == "20:30")

# work from home with no in/out times is a full 9h day on the calendar and in the Excel
import io
import datetime as dt
import app
import routes.attendance as ra
from openpyxl import load_workbook

leave_store.today_ist = lambda: "2026-12-16"
ra.today_ist = lambda: "2026-12-16"
ra._verified_admin = lambda: True
for e in ROSTER["employees"]:
    e["joined_date"] = "2026-12-01"
edit("wfh", "2026-12-04")
edit("wfh", "2026-12-18")                       # still in the future
q("INSERT INTO office_calendar (kind,title,start_date,end_date) VALUES ('holiday','Test','2026-12-03','2026-12-03')")
edit("wfh", "2026-12-03")                       # a holiday stays a holiday
edit("wfh", "2026-12-02")                       # has real times: those count
q("INSERT INTO daily_attendance (user_id,date,checkin_time,checkout_time) VALUES (?,?,?,?)",
  ("emp002", "2026-12-02", "10:00:00", "13:00:00"))
check("wfh no times is full on calendar", cal("2026-12-04")["status"] == "full" and cal("2026-12-04")["hours"] == 9.0)
check("future wfh not credited", cal("2026-12-18")["status"] == "none")
check("holiday wfh not credited", cal("2026-12-03")["status"] == "none")
check("real times win", cal("2026-12-02")["status"] == "half")


def excel():
    r = app.app.test_client().get("/api/attendance/export-sheets")
    rows = load_workbook(io.BytesIO(r.data))["Nupur"].iter_rows(min_row=5, values_only=True)
    return {x[0].day: x for x in rows if isinstance(x[0], dt.datetime) and x[0].month == 12}


sheet = excel()
check("excel wfh is full day 9h", sheet[4][6] == "Full Day" and sheet[4][4] in (dt.time(9, 0), dt.timedelta(hours=9), 9 / 24))
check("excel wfh has no overtime", not sheet[4][5] or sheet[4][5] in (dt.time(0, 0), dt.timedelta(0)))
check("excel holiday stays holiday", sheet[3][6] == "Holiday")
check("excel real times win", sheet[2][6] == "Half Day")
check("excel plain absence still Leave", sheet[1][6] == "Leave")

try:
    os.remove(tmp_path)
except PermissionError:
    pass                                    # Windows keeps app.py's handle open
print("FAILED: " + ", ".join(fails) if fails else "all passed")
sys.exit(1 if fails else 0)
