"""profile_game + routes/profile_game.py: raid, kudos, feed, titles, week strip.
Temp DB, stubbed roster and identity, like test_profile_routes.py."""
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
    {"id": "emp001", "name": "Vidit", "role": "Co-Founder"},
    {"id": "emp002", "name": "Nupur", "role": "Designer"},
    {"id": "emp003", "name": "Abhinav", "role": "Developer"},
    {"id": "emp010", "name": "Sid", "status": "left"},
]
utils._load_employees = lambda: {"employees": ROSTER}
TODAY = "2026-12-10"            # a Thursday
utils.today_ist = lambda: TODAY
utils.now_ist = lambda: "12:00:00"

import profile_store as store  # noqa: E402
import profile_game as game  # noqa: E402
import routes.profile as pr  # noqa: E402
import routes.profile_game as pg  # noqa: E402
from flask import Flask  # noqa: E402

app = Flask(__name__)
app.register_blueprint(pr.profile_bp)
app.register_blueprint(pg.profile_game_bp)
client = app.test_client()
session = {"uid": ""}
pr._uid = lambda: session["uid"]


def run(sql, args=()):
    conn = db.get_connection()
    with conn:
        conn.execute(sql, args)
    conn.close()


def get(url, status=200):
    r = client.get(url)
    assert r.status_code == status, (url, r.status_code, r.get_data(as_text=True))
    return r.get_json()


def post(url, body, status=200):
    r = client.post(url, json=body)
    assert r.status_code == status, (url, r.status_code, r.get_data(as_text=True))
    return r.get_json()


def xp(user, key, points, day, source="task"):
    run("INSERT INTO xp_events (user_id, source, source_key, title, points, confirmed_by, awarded_on) "
        "VALUES (?,?,?,?,?,?,?)", (user, source, key, key, points, "emp002", day))


# no session -> 401
get("/api/profile/game", 401)
post("/api/profile/kudos", {}, 401)
post("/api/profile/title", {}, 401)

session["uid"] = "emp003"

# raid: target is 3 per ACTIVE person (Sid left), badge xp is not a hit, last week is not this week
raid = get("/api/profile/game")["raid"]
assert raid["target"] == 9 and raid["hits"] == 0 and not raid["defeated"], raid
assert raid["week_start"] == "2026-12-07" and raid["days_left"] == 3, raid
xp("emp003", "t1", 100, "2026-12-08")
xp("emp003", "t2", 100, "2026-12-09")
xp("emp002", "t3", 100, "2026-12-09")
xp("emp002", "badge:x", 500, "2026-12-09", source="badge")
xp("emp002", "old", 100, "2026-12-04")            # previous week
xp("emp010", "ghost", 100, "2026-12-09")          # left employee
raid = get("/api/profile/game")["raid"]
assert raid["total_hits"] == 3 and raid["mine"] == 2, raid
assert raid["history"][0]["hits"] == 1 and not raid["history"][0]["defeated"], raid["history"][0]
for i in range(6):
    xp("emp001", f"v{i}", 100, "2026-12-10")
raid = get("/api/profile/game")["raid"]
assert raid["defeated"] and raid["hits"] == 9 and raid["total_hits"] == 9, raid

# kudos rules
assert get("/api/profile/game")["kudos_left"] == 0                      # own profile: nothing to send
post("/api/profile/kudos", {"to": "emp003", "tag": "Fast"}, 400)        # not yourself
post("/api/profile/kudos", {"to": "emp999", "tag": "Fast"}, 404)
post("/api/profile/kudos", {"to": "emp010", "tag": "Fast"}, 404)        # left
post("/api/profile/kudos", {"to": "emp002", "tag": "You rock"}, 400)    # fixed list only
assert post("/api/profile/kudos", {"to": "emp002", "tag": "Fast"})["left"] == 2
post("/api/profile/kudos", {"to": "emp002", "tag": "Helpful"}, 409)     # one per person per day
assert post("/api/profile/kudos", {"to": "emp001", "tag": "Creative"})["left"] == 1
run("INSERT INTO profile_kudos (from_id, to_id, tag, given_on) VALUES ('emp003','emp010','Fast',?)", (TODAY,))
post("/api/profile/kudos", {"to": "emp002", "tag": "Helpful"}, 429)     # 3 a day

# kudos are visible as a count to everyone; the list only to the owner
session["uid"] = "emp001"
seen = get("/api/profile/game?u=emp002")
assert seen["kudos_week"] == 1 and "kudos_received" not in seen and "week" in seen    # emp001 is an approver
session["uid"] = "emp003"
public = get("/api/profile/game?u=emp002")
assert public["kudos_week"] == 1 and "kudos_received" not in public and "week" not in public, public.keys()
session["uid"] = "emp002"
mine = get("/api/profile/game")
assert mine["kudos_received"] == [{"from": "Abhinav", "tag": "Fast", "date": TODAY}], mine["kudos_received"]
get("/api/profile/game?u=emp999", 404)

# feed: kudos, level-ups (Vidit: 6 x 100 = 600 xp -> level 2), the raid, newest first, no left employees
feed = get("/api/profile/game")["feed"]
texts = [f["text"] for f in feed]
assert "Abhinav gave kudos to Nupur: Fast" in texts, texts
assert "Vidit reached level 2, Maker" in texts, texts
assert any(t.startswith("The team beat") for t in texts), texts
assert not any("Sid" in t for t in texts), texts
assert [f["date"] for f in feed] == sorted((f["date"] for f in feed), reverse=True)

# titles: only unlocked ones; frame follows level
session["uid"] = "emp003"
me = get("/api/profile/game")
assert me["titles"] == ["Starter"], me["titles"]                         # 200 xp -> level 1
assert me["frame"] == "plain" and me["title"] == ""
post("/api/profile/title", {"title": "Legend"}, 400)
post("/api/profile/title", {"title": "Starter"})
assert get("/api/profile/game")["title"] == "Starter"
post("/api/profile/title", {"title": ""})
assert get("/api/profile/game")["title"] == ""
assert game.frame_for(2) == "plain" and game.frame_for(3) == "bronze" and game.frame_for(5) == "silver" \
    and game.frame_for(8) == "gold"

# week strip: Mon-Fri, check-ins, a holiday and leave are told apart
run("INSERT INTO daily_attendance (user_id, date, checkin_time) VALUES ('emp003','2026-12-07','10:00:00')")
run("INSERT INTO daily_attendance (user_id, date, checkin_time) VALUES ('emp003','2026-12-10','10:00:00')")
run("INSERT INTO office_calendar (kind, title, start_date, end_date) VALUES ('holiday','Test day','2026-12-08','2026-12-08')")
week = {d["day"]: d["state"] for d in get("/api/profile/game")["week"]}
assert week == {"Mon": "in", "Tue": "off", "Wed": "missed", "Thu": "in", "Fri": "later"}, week

print("profile game: all checks passed")
