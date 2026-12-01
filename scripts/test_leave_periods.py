"""Leave year runs from the joining anniversary, and unconverted overtime
expires 3 months after the day it was worked."""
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
import leave_store as ls  # noqa: E402

ROSTER = {"employees": [
    {"id": "nupur", "status": "active", "leave_year_start": "2025-09-03"},
    {"id": "happy", "status": "active", "leave_year_start": "2026-05-06"},
    {"id": "leap", "status": "active", "leave_year_start": "2024-02-29"},
    {"id": "founder", "status": "active"},
    {"id": "bad", "status": "active", "leave_year_start": "soon"},
]}
utils._load_employees = lambda: ROSTER
TODAY = ["2026-12-01"]
ls.today_ist = lambda: TODAY[0]


def q(sql, params=()):
    conn = db.get_connection()
    with conn:
        conn.execute(sql, params)
    conn.close()


def leave(uid, start, end, status="approved"):
    q("INSERT INTO employee_leave (user_id,start_date,end_date,status,leave_type) "
      "VALUES (?,?,?,?,'full')", (uid, start, end, status))


def comp(uid, days, created_utc):
    q("INSERT INTO comp_off_ledger (user_id,days,source_ot_hours,created_at) VALUES (?,?,?,?)",
      (uid, days, days * 24, created_utc))


def ot(uid, date, hours, created="2026-01-01 00:00:00"):
    q("INSERT INTO overtime_ledger (user_id,date,worked_hours,ot_hours,created_at) "
      "VALUES (?,?,?,?,?)", (uid, date, hours + 9, hours, created))


def reset():
    for t in ("employee_leave", "comp_off_ledger", "overtime_ledger"):
        q(f"DELETE FROM {t}")


# ── leave year from the joining date ──
assert ls.leave_period("nupur", "2026-12-01") == ("2026-09-03", "2027-09-02")
assert ls.leave_period("nupur", "2026-09-02") == ("2025-09-03", "2026-09-02")
assert ls.leave_period("nupur", "2026-09-03") == ("2026-09-03", "2027-09-02")
assert ls.leave_period("happy", "2027-01-15") == ("2026-05-06", "2027-05-05")
# a date before joining belongs to the first year, never one before it
assert ls.leave_period("happy", "2026-01-10") == ("2026-05-06", "2027-05-05")
# 29 February joiners: anniversary falls on 28 February in ordinary years
assert ls.leave_period("leap", "2025-03-01") == ("2025-02-28", "2026-02-27")
assert ls.leave_period("leap", "2028-03-01") == ("2028-02-29", "2029-02-27")
# no date, or an unreadable one, keeps the calendar year
assert ls.leave_period("founder", "2026-12-01") == ("2026-01-01", "2026-12-31")
assert ls.leave_period("bad", "2026-12-01") == ("2026-01-01", "2026-12-31")

# only leave inside the current leave year is counted
reset()
leave("nupur", "2026-08-31", "2026-09-04")   # Mon-Fri; 3rd and 4th are in the new year
leave("nupur", "2027-01-04", "2027-01-05")   # next calendar year, same leave year
b = ls.get_balance("nupur")
assert b["used"] == 4.0, b
assert b["remaining"] == 11.0, b
assert (b["period_start"], b["period_end"]) == ("2026-09-03", "2027-09-02"), b
assert ls.get_balance("nupur", on_date="2026-09-01")["used"] == 3.0
# an explicit year means the leave year that STARTS in it
assert ls.get_balance("nupur", year=2025)["period_start"] == "2025-09-03"

# extra days count in the leave year they were earned (IST date)
reset()
comp("nupur", 1, "2026-09-02 12:00:00")      # 2 Sep IST: previous year
comp("nupur", 2, "2026-09-02 20:00:00")      # 3 Sep 01:30 IST: this year
assert ls.get_balance("nupur")["comp_earned"] == 2.0

# a request after the anniversary is checked against the NEXT year's balance
reset()
leave("nupur", "2026-10-05", "2026-10-23")   # 15 days: this year is used up
assert ls.get_balance("nupur")["remaining"] == 0.0
assert ls._shortfall("nupur", "2026-12-07", "2026-12-08", "full") == 2.0
assert ls._shortfall("nupur", "2027-09-06", "2027-09-07", "full") == 0.0
# a pending request in the same year already claims balance; another year's doesn't
reset()
leave("nupur", "2026-10-05", "2026-10-22")   # 14 days approved, 1 free
leave("nupur", "2027-10-04", "2027-10-08", status="pending")
assert ls._shortfall("nupur", "2026-12-07", "2026-12-07", "full") == 0.0
leave("nupur", "2026-12-14", "2026-12-14", status="pending")
assert ls._shortfall("nupur", "2026-12-07", "2026-12-07", "full") == 1.0
assert ls._shortfall("nupur", "2026-12-07", "2026-12-07", "wfh") == 0.0

# ── overtime expires after 3 months ──
assert ls.OT_EXPIRY_MONTHS == 3
assert ls._overtime_cutoff("2026-12-01") == "2026-09-01"
assert ls._overtime_cutoff("2027-05-31") == "2027-02-28"   # month-end clamp
assert ls._overtime_cutoff("2027-02-15") == "2026-11-15"   # across a new year

reset()
ot("happy", "2026-08-31", 5)    # Monday, just too old
ot("happy", "2026-09-01", 4)    # Tuesday, exactly 3 months: still counts
ot("happy", "2026-11-30", 3)
assert ls.get_unconverted_ot_hours("happy") == 7.0
assert ls.get_balance("happy")["ot_pending_hours"] == 7.0

# expired hours cannot help reach 24
reset()
ot("happy", "2026-08-31", 20)
ot("happy", "2026-11-30", 10)
assert ls.convert_overtime_now("happy") == {"converted_days": 0.0, "pending_hours": 10.0}

# conversion uses the oldest hours first; the leftover keeps ITS OWN age
reset()
ot("happy", "2026-09-07", 10)
ot("happy", "2026-10-05", 10)
ot("happy", "2026-11-02", 10)
ot("happy", "2026-11-09", 6)
assert ls.convert_overtime_now("happy") == {"converted_days": 1.0, "pending_hours": 12.0}
# 24 used = 10 (Sep) + 10 (Oct) + 4 of the 2 Nov row. Left: 6 (2 Nov) + 6 (9 Nov).
TODAY[0] = "2027-02-02"
assert ls.get_unconverted_ot_hours("happy") == 12.0
TODAY[0] = "2027-02-03"          # 2 Nov leftover expires, 9 Nov stays
assert ls.get_unconverted_ot_hours("happy") == 6.0
TODAY[0] = "2027-02-10"
assert ls.get_unconverted_ot_hours("happy") == 0.0

# a leftover can be converted again later and still expires on its original date
TODAY[0] = "2026-12-01"
reset()
ot("happy", "2026-09-07", 30)
assert ls.convert_overtime_now("happy") == {"converted_days": 1.0, "pending_hours": 6.0}
ot("happy", "2026-11-30", 20)
assert ls.convert_overtime_now("happy") == {"converted_days": 1.0, "pending_hours": 2.0}

# an older style carry row (no work date in it) ages from when it was created
reset()
ot("happy", "carry-1a2b3c4d-1111-2222-3333-444455556666", 5, created="2026-08-01 10:00:00")
ot("happy", "carry-9f8e7d6c-1111-2222-3333-444455556666", 3, created="2026-11-01 10:00:00")
assert ls.get_unconverted_ot_hours("happy") == 3.0

os.remove(tmp_path)
print("OK: test_leave_periods")
