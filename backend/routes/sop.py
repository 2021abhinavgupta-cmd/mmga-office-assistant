"""
SOP Arcade -- gamified step-by-step playbooks (website building first).

The playbook content (stages, tasks, tools) lives in frontend/sop-data.js so
new SOPs are added there. This blueprint only stores each person's "runs":
one run = one real project played through one playbook. A run's state
(ticked tasks, saved references, taste choices, self-jury scores) is a JSON
blob; xp / progress / completed are copied out so the leaderboard can sum them.

Identity is the real session_token cookie (routes.leave._session_user_id),
never a body field. A run can only be read or changed by its owner; the
leaderboard shows names and totals only.

Routes:
  GET    /api/sop/runs?sop=website   my runs
  POST   /api/sop/runs               {sop, title} -> new run
  GET    /api/sop/runs/<id>          one of my runs
  PUT    /api/sop/runs/<id>          {data, xp, progress, completed, title?}
  DELETE /api/sop/runs/<id>          archive (never hard-deleted)
  GET    /api/sop/leaderboard        team XP totals
"""
from __future__ import annotations

import json
import re

from flask import Blueprint, jsonify, request

from db import get_connection
import utils

sop_bp = Blueprint("sop", __name__)

SOP_IDS = {"website"}          # playbooks that can be played (others are "coming soon")
MAX_DATA_BYTES = 200_000
MAX_XP = 50_000
_INACTIVE = {"inactive", "disabled", "left", "removed", "archived", "former"}

_DDL = """CREATE TABLE IF NOT EXISTS sop_runs (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    TEXT NOT NULL,
    sop_id     TEXT NOT NULL,
    title      TEXT NOT NULL,
    data       TEXT DEFAULT '{}',
    xp         INTEGER DEFAULT 0,
    progress   REAL DEFAULT 0,
    completed  INTEGER DEFAULT 0,
    archived   INTEGER DEFAULT 0,
    created_at TEXT DEFAULT (datetime('now')),
    updated_at TEXT DEFAULT (datetime('now'))
)"""

_COLS = "id, user_id, sop_id, title, data, xp, progress, completed, archived, created_at, updated_at"


def _conn():
    conn = get_connection()
    conn.execute(_DDL)
    return conn


def _uid() -> str:
    from routes.leave import _session_user_id
    return _session_user_id()


def _need_login():
    return jsonify({"error": "login required"}), 401


def _row(r) -> dict:
    try:
        data = json.loads(r[4] or "{}")
    except ValueError:
        data = {}
    return {"id": r[0], "user_id": r[1], "sop_id": r[2], "title": r[3], "data": data,
            "xp": r[5], "progress": r[6], "completed": bool(r[7]),
            "created_at": r[9], "updated_at": r[10]}


def _own(conn, run_id: int, uid: str):
    return conn.execute(f"SELECT {_COLS} FROM sop_runs WHERE id=? AND user_id=? AND archived=0",
                        (run_id, uid)).fetchone()


def _clean_title(v) -> str:
    return re.sub(r"\s+", " ", str(v or "")).strip()[:80]


@sop_bp.route("/api/sop/runs", methods=["GET"])
def list_runs():
    uid = _uid()
    if not uid:
        return _need_login()
    sop = request.args.get("sop", "")
    conn = _conn()
    try:
        sql = f"SELECT {_COLS} FROM sop_runs WHERE user_id=? AND archived=0"
        args = [uid]
        if sop:
            sql += " AND sop_id=?"
            args.append(sop)
        rows = conn.execute(sql + " ORDER BY updated_at DESC", args).fetchall()
    finally:
        conn.close()
    return jsonify({"runs": [_row(r) for r in rows]})


@sop_bp.route("/api/sop/runs", methods=["POST"])
def create_run():
    uid = _uid()
    if not uid:
        return _need_login()
    body = request.get_json(silent=True) or {}
    sop = str(body.get("sop") or "").strip()
    title = _clean_title(body.get("title"))
    if sop not in SOP_IDS:
        return jsonify({"error": "that playbook isn't open yet"}), 400
    if not title:
        return jsonify({"error": "give the project a name"}), 400
    conn = _conn()
    try:
        with conn:
            cur = conn.execute("INSERT INTO sop_runs (user_id, sop_id, title) VALUES (?,?,?)",
                               (uid, sop, title))
        r = conn.execute(f"SELECT {_COLS} FROM sop_runs WHERE id=?", (cur.lastrowid,)).fetchone()
    finally:
        conn.close()
    return jsonify(_row(r))


@sop_bp.route("/api/sop/runs/<int:run_id>", methods=["GET"])
def get_run(run_id: int):
    uid = _uid()
    if not uid:
        return _need_login()
    conn = _conn()
    try:
        r = _own(conn, run_id, uid)
    finally:
        conn.close()
    if not r:
        return jsonify({"error": "not found"}), 404
    return jsonify(_row(r))


@sop_bp.route("/api/sop/runs/<int:run_id>", methods=["PUT"])
def save_run(run_id: int):
    uid = _uid()
    if not uid:
        return _need_login()
    body = request.get_json(silent=True) or {}
    data = body.get("data")
    if not isinstance(data, dict):
        return jsonify({"error": "data must be an object"}), 400
    blob = json.dumps(data, ensure_ascii=False)
    if len(blob.encode("utf-8")) > MAX_DATA_BYTES:
        return jsonify({"error": "too much data in one build"}), 413
    try:
        xp = max(0, min(MAX_XP, int(body.get("xp") or 0)))
        progress = max(0.0, min(1.0, float(body.get("progress") or 0)))
    except (TypeError, ValueError):
        return jsonify({"error": "bad xp or progress"}), 400
    completed = 1 if body.get("completed") else 0
    title = _clean_title(body.get("title"))
    conn = _conn()
    try:
        if not _own(conn, run_id, uid):
            return jsonify({"error": "not found"}), 404
        with conn:
            conn.execute(
                "UPDATE sop_runs SET data=?, xp=?, progress=?, completed=?, "
                "title=COALESCE(NULLIF(?,''), title), updated_at=datetime('now') "
                "WHERE id=? AND user_id=?",
                (blob, xp, progress, completed, title, run_id, uid))
    finally:
        conn.close()
    return jsonify({"success": True})


@sop_bp.route("/api/sop/runs/<int:run_id>", methods=["DELETE"])
def archive_run(run_id: int):
    uid = _uid()
    if not uid:
        return _need_login()
    conn = _conn()
    try:
        with conn:
            cur = conn.execute("UPDATE sop_runs SET archived=1 WHERE id=? AND user_id=? AND archived=0",
                               (run_id, uid))
    finally:
        conn.close()
    if not cur.rowcount:
        return jsonify({"error": "not found"}), 404
    return jsonify({"success": True})


@sop_bp.route("/api/sop/leaderboard", methods=["GET"])
def leaderboard():
    uid = _uid()
    if not uid:
        return _need_login()
    people = {}
    for e in utils._load_employees().get("employees", []):
        if str(e.get("status", "active")).strip().lower() not in _INACTIVE:
            people[e.get("id")] = e.get("name") or e.get("id")
    conn = _conn()
    try:
        rows = conn.execute(
            "SELECT user_id, SUM(xp), SUM(completed), COUNT(*) FROM sop_runs "
            "WHERE archived=0 GROUP BY user_id").fetchall()
    finally:
        conn.close()
    board = [{"user_id": r[0], "name": people[r[0]], "xp": int(r[1] or 0),
              "completed": int(r[2] or 0), "builds": int(r[3] or 0), "me": r[0] == uid}
             for r in rows if r[0] in people]
    board.sort(key=lambda x: (-x["xp"], x["name"]))
    return jsonify({"board": board})
