"""Next-working-day reminder for no login / half day / no check-out: in the app
and on WhatsApp, telling the person to contact Noorish."""
import os
import sys
import tempfile
from datetime import date, datetime

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

fd, tmp_path = tempfile.mkstemp(suffix=".db")
os.close(fd)

import db  # noqa: E402
db.DB_PATH = tmp_path
db.init_db()

import utils  # noqa: E402
import wa_outbox  # noqa: E402
import attendance_notice as an  # noqa: E402


def person(uid, name, **extra):
    return {"id": uid, "name": name, "status": "active", "whatsapp": "+9100000000" + uid[-2:], **extra}


ROSTER = {"employees": [
    person("emp001", "Vidit"), person("emp004", "Kshitij"),
    person("emp002", "Nupur"), person("emp003", "Abhinav"), person("emp006", "Lakshmi"),
    person("emp007", "Charulata"), person("emp008", "Happy"), person("emp009", "Noorish"),
    person("emp012", "Saurav", leave_year_start="2026-12-15"),
    {"id": "emp050", "name": "Nonumber", "status": "active"},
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


def attend(uid, day, cin, cout):
    q("INSERT OR REPLACE INTO daily_attendance (user_id,date,checkin_time,checkout_time) "
      "VALUES (?,?,?,?)", (uid, day, cin, cout))


def at(text):
    return datetime.fromisoformat(text)


def to(uid):
    jid = wa_outbox.wa_jid(next(e for e in ROSTER["employees"] if e["id"] == uid)["whatsapp"])
    return [t for j, t in SENT if j == jid]


# ── which day is being checked ──
assert an.previous_working_day(date(2026, 12, 2)) == date(2026, 12, 1)
assert an.previous_working_day(date(2026, 12, 7)) == date(2026, 12, 4)   # Monday -> Friday
q("INSERT INTO office_calendar (kind,title,start_date,end_date) VALUES ('holiday','H','2026-12-08','2026-12-08')")
assert an.previous_working_day(date(2026, 12, 9)) == date(2026, 12, 7)   # skips the holiday

# ── what counts as a problem (5h or more is a full day) ──
assert an.problem(None, None) == ("absent", None)
assert an.problem("10:00:00", None) == ("no_checkout", None)
assert an.problem("10:00:00", "14:59:00")[0] == "half"
assert an.problem("10:00:00", "15:00:00") is None
assert an.problem("junk", "15:00:00") is None        # unreadable: never accuse anyone

# ── nobody logged in at all: say nothing ──
assert an.run_daily(at("2026-12-02T10:30:00"))["sent"] == 0 and not SENT

D = "2026-12-01"
attend("emp002", D, "10:00:00", "19:00:00")     # fine
attend("emp003", D, "10:40:00", "14:10:00")     # half day
attend("emp006", D, "10:05:00", None)           # no check-out
q("INSERT INTO daily_attendance (user_id,date,checkin_time) VALUES ('emp007',?,NULL)", (D,))  # heartbeat only
q("INSERT INTO employee_leave (user_id,start_date,end_date,status,leave_type) "
  "VALUES ('emp008',?,?,'approved','full')", (D, D))

# ── only in the window, only on a working day ──
for outside in ("2026-12-02T09:59:00", "2026-12-02T13:00:00", "2026-12-05T10:30:00"):
    assert an.run_daily(at(outside))["sent"] == 0, outside
assert not SENT

res = an.run_daily(at("2026-12-02T10:00:00"))
who = {uid for uid in ("emp001", "emp002", "emp003", "emp004", "emp006", "emp007",
                       "emp008", "emp009", "emp012") if to(uid)}
# founders, the full day, approved leave and the not-yet-joined person get nothing
assert who == {"emp003", "emp006", "emp007", "emp009"}, who
assert res["sent"] == 4, res

half = to("emp003")[0]
assert "Yesterday (Tue 1 Dec)" in half and "half day" in half, half
assert "10:40 AM" in half and "2:10 PM" in half and "3h 30m" in half and "5h" in half, half
assert "contact Noorish" in half, half
assert "no check-out" in to("emp006")[0]
assert "no login" in to("emp007")[0] and "contact Noorish" in to("emp007")[0]
# Noorish is not told to contact herself
assert "contact Noorish" not in to("emp009")[0] and "Vidit or Kshitij" in to("emp009")[0]

# once only
count = len(SENT)
assert an.run_daily(at("2026-12-02T10:05:00"))["sent"] == 0 and len(SENT) == count

# ── in the app: own notices only, even without a WhatsApp number ──
mine = an.pending_for("emp003", at("2026-12-02T11:00:00"))
assert len(mine) == 1 and mine[0]["day"] == D and "half day" in mine[0]["message"], mine
assert len(an.pending_for("emp050", at("2026-12-02T11:00:00"))) == 1
assert an.pending_for("emp002", at("2026-12-02T11:00:00")) == []
# someone else cannot dismiss it; the owner can
assert an.dismiss("emp006", mine[0]["id"]) is False
assert an.dismiss("emp003", mine[0]["id"]) is True
assert an.pending_for("emp003", at("2026-12-02T11:00:00")) == []

# ── a corrected record or an approved leave removes the card ──
assert len(an.pending_for("emp006", at("2026-12-03T11:00:00"))) == 1
attend("emp006", D, "10:05:00", "19:00:00")
assert an.pending_for("emp006", at("2026-12-03T11:00:00")) == []
q("INSERT INTO employee_leave (user_id,start_date,end_date,status,leave_type) "
  "VALUES ('emp007',?,?,'approved','full')", (D, D))
assert an.pending_for("emp007", at("2026-12-03T11:00:00")) == []
# old cards stop showing after a week
assert an.pending_for("emp009", at("2026-12-20T11:00:00")) == []

# ── a pending leave request counts as already asked; approved WFH counts as a full day ──
SENT.clear()
D2 = "2026-12-02"
attend("emp002", D2, "10:00:00", "19:00:00")
for uid, status, kind in (("emp003", "pending", "full"), ("emp006", "approved", "wfh")):
    q("INSERT INTO employee_leave (user_id,start_date,end_date,status,leave_type) VALUES (?,?,?,?,?)",
      (uid, D2, D2, status, kind))
an.run_daily(at("2026-12-03T10:30:00"))
assert not to("emp003") and not to("emp006") and len(to("emp007")) == 1

# ── if queueing fails the next run tries again ──
SENT.clear()
q("DELETE FROM attendance_notices")
real = wa_outbox.enqueue


def boom(*a, **k):
    raise RuntimeError("outbox down")


wa_outbox.enqueue = boom
an.run_daily(at("2026-12-03T10:40:00"))
wa_outbox.enqueue = real
an.run_daily(at("2026-12-03T10:45:00"))
assert len(to("emp007")) == 1

# a Monday reminder names the Friday instead of saying "yesterday"
SENT.clear()
attend("emp002", "2026-12-04", "10:00:00", "19:00:00")
an.run_daily(at("2026-12-07T10:30:00"))
assert to("emp007") and "Yesterday" not in to("emp007")[0] and "Fri 4 Dec" in to("emp007")[0]

# ── web routes use the signed-in person, nothing from the request ──
from flask import Flask  # noqa: E402
import routes.leave  # noqa: E402
from routes.attendance_notice import attendance_notice_bp  # noqa: E402

an._now = lambda: at("2026-12-20T11:00:00")    # every notice above is over a week old
app = Flask(__name__)
app.register_blueprint(attendance_notice_bp)
client = app.test_client()
routes.leave._session_user_id = lambda: ""
assert client.get("/api/attendance-notices?user_id=emp006").status_code == 401
assert client.post("/api/attendance-notices/1/seen").status_code == 401
routes.leave._session_user_id = lambda: "emp003"
assert client.get("/api/attendance-notices?user_id=emp006").get_json() == {"notices": []}
assert client.post("/api/attendance-notices/999999/seen").status_code == 404
os.environ["STORAGE_SYNC_TOKEN"] = "t0ken"
assert client.get("/api/companion/attendance-notices").status_code == 401
count = len(SENT)
preview = client.get("/api/companion/attendance-notices?token=t0ken")
assert preview.status_code == 200 and "would_remind" in preview.get_json() and len(SENT) == count

os.remove(tmp_path)
print("OK: test_attendance_notice")
