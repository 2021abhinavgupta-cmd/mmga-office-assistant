"""People ask for a correction to their own day; nothing changes until Noorish
approves. Noorish's own requests apply at once."""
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
import hr_edits  # noqa: E402


def person(uid, name):
    return {"id": uid, "name": name, "status": "active", "whatsapp": "+9100000000" + uid[-2:]}


ROSTER = {"employees": [person("emp001", "Vidit"), person("emp002", "Nupur"), person("emp009", "Noorish")]}
utils._load_employees = lambda: ROSTER
SENT = []
wa_outbox.enqueue = lambda jid, text, *a, **k: SENT.append((jid, text)) or True
hr_edits._today = lambda: "2026-12-16"
leave_store.today_ist = lambda: "2026-12-16"
fails = []


def check(name, cond):
    print(("ok   " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)


def refused(name, fn, *args):
    try:
        fn(*args)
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


def times(uid="emp002", day="2026-12-15"):
    row = one("SELECT checkin_time, checkout_time FROM daily_attendance WHERE user_id=? AND date=?", (uid, day))
    return tuple(row) if row else None


def told(uid):
    number = "9100000000" + uid[-2:]
    return [t for j, t in SENT if j.startswith(number)]


def ask(action, data=None, day="2026-12-15", user="emp002", reason="was at a shoot"):
    return hr_edits.request_change(user, day, action, data or {}, reason)


q("INSERT INTO daily_attendance (user_id,date,checkin_time,checkout_time) VALUES (?,?,?,?)",
  ("emp002", "2026-12-15", "12:20:00", "19:40:00"))

refused("reason needed", hr_edits.request_change, "emp002", "2026-12-15", "office_work", {}, "  ")
refused("future day", hr_edits.request_change, "emp002", "2026-12-17", "office_work", {}, "x")
refused("leave goes through Apply", hr_edits.request_change, "emp002", "2026-12-15", "leave", {}, "x")
refused("bad times refused when asked", hr_edits.request_change, "emp002", "2026-12-15", "times",
        {"checkin": "19:00", "checkout": "10:00"}, "x")
refused("nothing to remove refused when asked", hr_edits.request_change, "emp002", "2026-12-15", "remove",
        {"what": "leave"}, "x")
check("refusals leave no request", not hr_edits.pending_requests())

out = ask("times", {"checkin": "10:30", "checkout": "20:30"})
rid = out.get("request_id")
check("request is pending", out.get("pending") is True and bool(rid))
check("nothing changed yet", times() == ("12:20:00", "19:40:00"))
check("no overtime written yet",
      one("SELECT 1 FROM overtime_ledger WHERE user_id='emp002' AND date='2026-12-15'") is None)
check("Noorish told", any("Nupur" in t and "2026-12-15" in t and "was at a shoot" in t for t in told("emp009")))
listed = hr_edits.pending_requests()
check("listed with a summary", len(listed) == 1 and listed[0]["user_id"] == "emp002"
      and "10:30 - 20:30" in listed[0]["summary"])
check("own list", [r["id"] for r in hr_edits.pending_requests("emp002")] == [rid]
      and not hr_edits.pending_requests("emp001"))

rid2 = ask("times", {"checkin": "10:00", "checkout": "20:00"})["request_id"]
check("asking again replaces the earlier one", [r["id"] for r in hr_edits.pending_requests()] == [rid2])

refused("founder cannot approve", hr_edits.decide_request, "emp001", rid2, True, "")
refused("person cannot approve", hr_edits.decide_request, "emp002", rid2, True, "")
hr_edits.decide_request("emp009", rid2, True, "")
check("approval applies the times", times() == ("10:00:00", "20:00:00"))
check("person told it is approved", any("approved" in t and "2026-12-15" in t for t in told("emp002")))
log = one("SELECT action, editor, reason FROM hr_edit_log ORDER BY id DESC")
check("logged", tuple(log) == ("times", "emp009", "was at a shoot"))
refused("cannot decide twice", hr_edits.decide_request, "emp009", rid2, False, "")

rid = ask("office_work", day="2026-12-14")["request_id"]
hr_edits.decide_request("emp009", rid, False, "you were in office")
check("rejected changes nothing", "2026-12-14" not in hr_edits.marked_days("emp002", "office_work"))
check("person told why", any("did not approve" in t and "you were in office" in t for t in told("emp002")))

rid = ask("office_work", day="2026-12-14")["request_id"]
refused("another person cannot withdraw it", hr_edits.cancel_request, "emp001", rid)
hr_edits.cancel_request("emp002", rid)
check("withdrawn", not hr_edits.pending_requests())

# approving something that no longer makes sense keeps it pending
q("INSERT INTO employee_leave (user_id,start_date,end_date,status,leave_type) VALUES (?,?,?,?,?)",
  ("emp002", "2026-12-11", "2026-12-11", "approved", "full"))
rid = ask("remove", {"what": "leave"}, day="2026-12-11")["request_id"]
q("UPDATE employee_leave SET status='cancelled' WHERE start_date='2026-12-11'")
refused("stale request cannot be applied", hr_edits.decide_request, "emp009", rid, True, "")
check("stays pending for a reject", [r["id"] for r in hr_edits.pending_requests()] == [rid])
hr_edits.decide_request("emp009", rid, False, "")

rid = ask("times", {"checkin": "09:30"})["request_id"]
hr_edits.decide_request("emp009", rid, True, "")
check("blank out keeps the recorded out time", times() == ("09:30:00", "20:00:00"))
q("UPDATE daily_attendance SET checkin_time='10:00:00' WHERE user_id='emp002' AND date='2026-12-15'")

n = len(SENT)
out = ask("office_work", day="2026-12-14", user="emp009")
check("Noorish's own applies at once", out.get("pending") is False
      and "2026-12-14" in hr_edits.marked_days("emp009", "office_work") and len(SENT) == n)

# routes: identity comes from the session
import app  # noqa: E402
import routes.hr_edits as rh  # noqa: E402

who = {"id": "emp002"}
rh._require_session = lambda: (who["id"], None)
c = app.app.test_client()
r = c.post("/api/hr/edit", json={"person": "emp009", "date": "2026-12-15", "action": "office_work", "reason": "x"})
body = r.get_json() or {}
check("route ignores a person in the body", r.status_code == 200 and body.get("pending") is True
      and hr_edits.pending_requests()[0]["user_id"] == "emp002")
rid = body.get("request_id")
check("day is your own",
      (c.get("/api/hr/day?date=2026-12-15&person=emp009").get_json() or {}).get("checkin") == "10:00")
check("own requests listed",
      [x["id"] for x in (c.get("/api/hr/requests").get_json() or {}).get("requests", [])] == [rid])
check("others cannot decide", c.post(f"/api/hr/requests/{rid}/approve", json={}).status_code == 403)
check("others cannot list people", c.get("/api/hr/people").status_code == 403)
who["id"] = "emp009"
d = c.get("/api/hr/requests").get_json() or {}
check("Noorish sees all with can_decide", d.get("can_decide") is True and len(d.get("requests", [])) == 1)
check("Noorish approves by route", c.post(f"/api/hr/requests/{rid}/approve", json={}).status_code == 200
      and "2026-12-15" in hr_edits.marked_days("emp002", "office_work"))

# Noorish can still change anyone's day directly, and they are told
n = len(told("emp002"))
r = c.post("/api/hr/edit", json={"person": "emp002", "date": "2026-12-09", "action": "leave",
                                 "leave_type": "half", "reason": "told me"})
check("Noorish edits another person directly", r.status_code == 200 and r.get_json().get("pending") is False
      and hr_edits.day_state("emp002", "2026-12-09")["leave"] == {"type": "half", "status": "approved"})
check("they are told", len(told("emp002")) == n + 1 and "Noorish updated your 2026-12-09" in told("emp002")[-1])
n = len(SENT)
r = c.post("/api/hr/edit", json={"date": "2026-12-08", "action": "wfh"})
check("Noorish marks her own WFH directly", r.status_code == 200
      and hr_edits.day_state("emp009", "2026-12-08")["wfh"] is True and len(SENT) == n)
check("she sees another person's day",
      c.get("/api/hr/day?date=2026-12-09&person=emp002").get_json()["leave"]["type"] == "half")
refused("direct edit is hers only", hr_edits.edit_for, "emp001", "emp002", "2026-12-09", "office_work", {}, "")

try:
    os.remove(tmp_path)
except PermissionError:
    pass                                    # Windows keeps app.py's handle open
print("FAILED: " + ", ".join(fails) if fails else "all passed")
sys.exit(1 if fails else 0)
