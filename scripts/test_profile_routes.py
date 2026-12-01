"""routes/profile.py through a real Flask test client. Temp DB, config and
upload folder; identity is stubbed the way test_leave_routes.py does it."""
import io
import json
import os
import sys
import tempfile
from pathlib import Path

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
TODAY = "2026-12-10"
utils.today_ist = lambda: TODAY
utils.now_ist = lambda: "12:00:00"

import profile_store as store  # noqa: E402
from flask import Flask  # noqa: E402
from PIL import Image  # noqa: E402
import routes.profile as pr  # noqa: E402

CFG = json.loads(store.CONFIG_PATH.read_text(encoding="utf-8"))
CFG["launch_date"] = "2026-12-01"
cfg_path = Path(tempfile.mkdtemp()) / "profile.json"
cfg_path.write_text(json.dumps(CFG), encoding="utf-8")
store.CONFIG_PATH = cfg_path
pr.UPLOAD_DIR = Path(tempfile.mkdtemp())

app = Flask(__name__)
app.register_blueprint(pr.profile_bp)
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


def post(url, status=200, **kw):
    r = client.post(url, **kw)
    assert r.status_code == status, (url, r.status_code, r.get_data(as_text=True))
    return r.get_json()


# ── no session: 401 everywhere ────────────────────────────────────────
for url in ("/api/profile", "/api/profile/people", "/api/profile/confirmations", "/api/profile/admin"):
    get(url, 401)
for url in ("/api/profile/confirm", "/api/profile/quote", "/api/profile/photo",
            "/api/profile/badges", "/api/profile/xp/1/void", "/api/profile/rewards/decide"):
    post(url, 401, json={})

run("INSERT INTO standup_tasks (user_id, date, title, status, delegated_from) "
    "VALUES ('emp003','2026-12-09','Secret client deck','done','Nupur')")
run("INSERT INTO daily_attendance (user_id, date, checkin_time, last_seen_at) "
    "VALUES ('emp003',?, '10:00:00','11:58:00')", (TODAY,))

# ── what each viewer sees ─────────────────────────────────────────────
PRIVATE = ("stats", "rank", "rewards", "xp_log")
session["uid"] = "emp002"
other = get("/api/profile?u=emp003")
assert other["view"] == "public" and other["name"] == "Abhinav" and other["online"] is True
assert not any(k in other for k in PRIVATE), other.keys()
assert set(other["level"]) == {"level", "name"} and other["badges"] == []
assert "Secret client deck" not in json.dumps(other)

session["uid"] = "emp003"
own = get("/api/profile")
assert own["view"] == "own" and all(k in own for k in PRIVATE)
assert len(own["badges"]) == 5 and "next" in own["level"] and own["stats"]["missions"] == 1

session["uid"] = "emp001"
boss = get("/api/profile?u=emp003")
assert boss["view"] == "approver" and all(k in boss for k in PRIVATE)
get("/api/profile?u=emp010", 404)
get("/api/profile?u=emp999", 404)
assert [p["user_id"] for p in get("/api/profile/people")["people"]] == ["emp001", "emp002", "emp003"]

# ── confirming ────────────────────────────────────────────────────────
session["uid"] = "emp002"
item = get("/api/profile/confirmations")["items"][0]
session["uid"] = "emp003"
post("/api/profile/confirm", 403, json={"user_id": "emp003", "task_key": item["task_key"],
                                        "action": "confirm", "viewer_id": "emp002"})
session["uid"] = "emp002"
post("/api/profile/confirm", 400, json={"user_id": "emp003", "task_key": item["task_key"], "action": "x"})
assert post("/api/profile/confirm", json={"user_id": "emp003", "task_key": item["task_key"],
                                          "action": "confirm"})["points"] == 100
# a badge shows publicly without its reason, counts or XP
session["uid"] = "emp001"
post("/api/profile/badges", json={"user_id": "emp003", "code": "the_clutch", "reason": "private reason"})
session["uid"] = "emp002"
shown = get("/api/profile?u=emp003")["badges"]
assert [set(b) for b in shown] == [{"code", "name", "description", "earned_on"}]

# ── approver-only routes ──────────────────────────────────────────────
get("/api/profile/admin", 403)
post("/api/profile/badges", 403, json={"user_id": "emp003", "code": "team_player", "reason": "r"})
post("/api/profile/xp/1/void", 403, json={"reason": "r"})
post("/api/profile/rewards/decide", 403, json={"user_id": "emp003", "level": 6, "approve": True})
session["uid"] = "emp001"
assert get("/api/profile/admin") == {"eligible": []}
post("/api/profile/rewards/decide", 400, json={"user_id": "emp003", "level": "six", "approve": True})
post("/api/profile/rewards/decide", 400, json={"user_id": "emp003", "level": 6, "approve": "yes"})

# ── quote ─────────────────────────────────────────────────────────────
session["uid"] = "emp003"
assert len(post("/api/profile/quote", json={"quote": "x" * 200})["quote"]) == 80
assert post("/api/profile/quote", json={"quote": "  Build.\n\n Ship.  "})["quote"] == "Build. Ship."


# ── photo ─────────────────────────────────────────────────────────────
def image_bytes(size, fmt="PNG"):
    buf = io.BytesIO()
    Image.new("RGB", size, (200, 90, 30)).save(buf, fmt)
    return buf.getvalue()


def upload(raw, status=200, name="me.png"):
    return post("/api/profile/photo", status, data={"photo": (io.BytesIO(raw), name)},
                content_type="multipart/form-data")


first = upload(image_bytes((2000, 1500)))["photo"]
assert first.startswith("/uploads/profile/emp003_") and first.endswith(".jpg")
saved = pr.UPLOAD_DIR / "profile" / first.rsplit("/", 1)[1]
with Image.open(saved) as im:
    assert im.format == "JPEG" and max(im.size) <= 800
upload(b"just some text", 400)
upload(b"0" * (4 * 1024 * 1024), 413)
upload(image_bytes((6000, 6000)), 400)
upload(image_bytes((20, 20), "GIF"), 400)
post("/api/profile/photo", 400, data={}, content_type="multipart/form-data")
assert get("/api/profile")["photo"] == first and saved.exists()
second = upload(image_bytes((100, 100), "WEBP"))["photo"]
assert second != first and not saved.exists()

# Many phone cameras save multi-picture JPEGs, which Pillow calls MPO.
buf = io.BytesIO()
Image.new("RGB", (300, 200), (10, 20, 30)).save(
    buf, "MPO", save_all=True, append_images=[Image.new("RGB", (300, 200))])
with Image.open(io.BytesIO(buf.getvalue())) as check:
    assert check.format == "MPO"
upload(buf.getvalue(), name="phone.jpg")
print("OK")
