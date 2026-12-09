"""Check in before 12:00 on working days: two late days a month are warnings, the
third onwards is a half day; the person and Noorish are told; leave is ignored."""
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
import late_rule as lr  # noqa: E402


def person(uid, name, **extra):
    return {"id": uid, "name": name, "status": "active", "whatsapp": "+9100000000" + uid[-2:], **extra}


ROSTER = {"employees": [
    person("emp001", "Vidit"), person("emp004", "Kshitij"), person("emp002", "Nupur"),
    person("emp003", "Abhinav"), person("emp006", "Lakshmi"), person("emp009", "Noorish"),
    person("emp010", "Gone", status="left"),
]}
utils._load_employees = lambda: ROSTER
SENT = []
wa_outbox.enqueue = lambda jid, text, *a, **k: SENT.append((jid, text)) or True


def q(sql, params=()):
    conn = db.get_connection()
    with conn:
        conn.execute(sql, params)
    conn.close()


def attend(uid, day, cin, cout="20:00:00"):
    q("INSERT OR REPLACE INTO daily_attendance (user_id,date,checkin_time,checkout_time) "
      "VALUES (?,?,?,?)", (uid, day, cin, cout))


def leave(uid, day, status="approved", kind="full"):
    conn = db.get_connection()
    leave_store._ensure(conn)
    conn.close()
    q("INSERT INTO employee_leave (user_id,start_date,end_date,status,leave_type) VALUES (?,?,?,?,?)",
      (uid, day, day, status, kind))


def to(uid):
    jid = wa_outbox.wa_jid(next(e for e in ROSTER["employees"] if e["id"] == uid)["whatsapp"])
    return [t for j, t in SENT if j == jid]


# â”€â”€ what counts as late â”€â”€
attend("emp002", "2026-12-07", "13:00:00")   # before the rule started
attend("emp002", "2026-12-08", "11:29:59")   # in time
attend("emp002", "2026-12-09", "11:30:00")   # late 1
attend("emp002", "2026-12-10", "11:45:00")   # late 2
attend("emp002", "2026-12-11", "11:50:00")   # late 3 -> half day
attend("emp002", "2026-12-12", "14:00:00")   # Saturday
q("INSERT INTO office_calendar (kind,title,start_date,end_date) VALUES ('holiday','H','2026-12-14','2026-12-14')")
attend("emp002", "2026-12-14", "14:00:00")   # public holiday
leave("emp002", "2026-12-15", "approved", "half")
attend("emp002", "2026-12-15", "14:00:00")   # on leave
leave("emp002", "2026-12-16", "pending")
attend("emp002", "2026-12-16", "14:00:00")   # leave asked for, not decided
leave("emp002", "2026-12-17", "approved", "wfh")
attend("emp002", "2026-12-17", "12:05:00")   # WFH is not leave: late 4
leave("emp002", "2026-12-18", "rejected")
attend("emp002", "2026-12-18", "12:05:00")   # rejected leave: late 5

assert lr.late_days("emp002", "2026-12") == [
    "2026-12-09", "2026-12-10", "2026-12-11", "2026-12-17", "2026-12-18"], lr.late_days("emp002", "2026-12")
assert lr.half_days("emp002", "2026-12") == {"2026-12-11", "2026-12-17", "2026-12-18"}
assert lr.half_days("emp002", "2027-01") == set()          # the count restarts every month

attend("emp001", "2026-12-09", "15:00:00")
assert lr.late_days("emp001", "2026-12") == []             # founders are exempt

# â”€â”€ telling the person and Noorish, once â”€â”€
assert lr.notify("emp002", "2026-12-09") is True
assert lr.notify("emp002", "2026-12-09") is False          # once per day
assert len(to("emp002")) == 1 and "late arrival 1 of 2" in to("emp002")[0] and "11:30 AM" in to("emp002")[0]
assert len(to("emp009")) == 1 and "Nupur" in to("emp009")[0] and "Late arrival 1 of 2" in to("emp009")[0]
SENT.clear()
assert lr.notify("emp002", "2026-12-11") is True
assert "half day" in to("emp002")[0] and "half day" in to("emp009")[0]
SENT.clear()
assert lr.notify("emp002", "2026-12-08") is False          # on time
assert lr.notify("emp002", "2026-12-15") is False          # on leave
assert SENT == []

# Noorish being late goes to the founders
attend("emp009", "2026-12-09", "12:10:00")
assert lr.notify("emp009", "2026-12-09") is True
assert len(to("emp009")) == 1 and len(to("emp001")) == 1 and len(to("emp004")) == 1
SENT.clear()

# the sweep covers check-ins that never opened Lumina (WhatsApp "in")
attend("emp006", "2026-12-09", "12:40:00")
attend("emp010", "2026-12-09", "12:40:00")                  # left the company
assert lr.sweep("2026-12-09") == 1 and len(to("emp006")) == 1
assert lr.sweep("2026-12-09") == 0
SENT.clear()

# â”€â”€ in-app warning card â”€â”€
cards = lr.pending_for("emp002", "2026-12-11")
assert [c["day"] for c in cards] == ["2026-12-09", "2026-12-11"], cards
assert cards[0]["seen_url"] == f"/api/late-notices/{cards[0]['id']}/seen"
assert lr.dismiss("emp003", cards[0]["id"]) is False        # not yours
assert lr.dismiss("emp002", cards[0]["id"]) is True
assert [c["day"] for c in lr.pending_for("emp002", "2026-12-11")] == ["2026-12-11"]
attend("emp002", "2026-12-11", "10:00:00")                  # HR corrected the time
assert lr.pending_for("emp002", "2026-12-11") == []
attend("emp002", "2026-12-11", "11:50:00")

# â”€â”€ half day shows in the calendar and the Excel rules â”€â”€
days = leave_store.calendar_days("emp002", 2026, 12)
assert days["2026-12-11"]["status"] == "half" and days["2026-12-11"]["late"] is True
assert days["2026-12-09"]["status"] == "full" and days["2026-12-09"]["late"] is True

from routes.attendance import _hours_and_day_type  # noqa: E402
assert _hours_and_day_type("14:00:00", "20:00:00", False, late_half=True)[1] == "Half Day"
assert _hours_and_day_type("14:00:00", "20:00:00", False)[1] == "Full Day"
assert _hours_and_day_type("14:00:00", None, False, late_half=True)[1] == "Incomplete"

# the real Excel download
import io  # noqa: E402
from flask import Flask  # noqa: E402
from openpyxl import load_workbook  # noqa: E402
import routes.attendance as ra  # noqa: E402

ra._verified_admin = lambda: True
ra._load_employees = lambda: ROSTER
ra.today_ist = lambda: "2026-12-18"
app = Flask(__name__)
app.register_blueprint(ra.attendance_bp)
resp = app.test_client().get("/api/attendance/export-sheets")
assert resp.status_code == 200, resp.status_code
sheet = load_workbook(io.BytesIO(resp.data))["Nupur"]
rows = {r[0].date().isoformat(): (r[6], r[9]) for r in sheet.iter_rows(values_only=True)
        if hasattr(r[0], "date")}
assert rows["2026-12-09"] == ("Full Day", "Late check-in"), rows["2026-12-09"]
assert rows["2026-12-11"] == ("Half Day", "Late check-in (half day)"), rows["2026-12-11"]
assert rows["2026-12-08"][0] == "Full Day"

import leave_store
b = leave_store.get_balance("emp002", on_date="2026-12-20")
assert b["used"] == 2.0, b   # 0.5 half-day leave + 3 late half days (11th, 17th, 18th) x 0.5
assert any(x["kind"] == "late" and x["start"] == "2026-12-11" and x["days"] == 0.5 for x in b["details"]), b["details"]
assert any(x["kind"] == "leave" and x["start"] == "2026-12-15" for x in b["details"])
print("ALL PASS")
