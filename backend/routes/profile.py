"""
My Profile API. The page is frontend/profile.html.

Identity is the real session_token cookie, never a body or query field.
Private numbers (XP, stats, rank, rewards, XP log) are left out of the
response for colleagues; the page never receives them.

Routes:
  GET  /api/profile?u=                 a profile (own, approver or public view)
  GET  /api/profile/people             teammates, for search
  GET  /api/profile/confirmations      work waiting for my confirmation
  POST /api/profile/confirm            {user_id, task_key, action: confirm|dismiss}
  POST /api/profile/quote              {quote}
  POST /api/profile/photo              multipart "photo"
  GET  /api/profile/admin              rewards waiting for a decision
  POST /api/profile/badges             {user_id, code, reason}
  POST /api/profile/xp/<id>/void       {reason}
  POST /api/profile/rewards/decide     {user_id, level, approve}
"""
from __future__ import annotations

from datetime import datetime
from functools import wraps
from pathlib import Path

from flask import Blueprint, jsonify, request

import profile_stats
import profile_store as store
import utils

profile_bp = Blueprint("profile", __name__)

UPLOAD_DIR = Path(__file__).parent.parent.parent / "logs" / "uploads"
AVATAR_DIR = Path(__file__).parent.parent.parent / "frontend" / "avatars"
_ONLINE_SECONDS = 300


def _uid() -> str:
    from routes.leave import _session_user_id
    return _session_user_id()


def _signed_in(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        uid = _uid()
        if not uid:
            return jsonify({"error": "login required"}), 401
        try:
            return view(uid, *args, **kwargs)
        except store.ProfileError as e:
            return jsonify({"error": str(e)}), e.status
    return wrapper


def _approver_only(uid: str) -> None:
    if uid not in store.APPROVERS:
        raise store.ProfileError("Only Vidit or Kshitij can do that.", 403)


def _body() -> dict:
    body = request.get_json(silent=True)
    return body if isinstance(body, dict) else {}


def _photo_url(user_id: str, uploaded: str) -> str:
    if uploaded:
        return uploaded
    return f"avatars/{user_id}.jpg" if (AVATAR_DIR / f"{user_id}.jpg").exists() else ""


def _online(user_id: str, today: str) -> bool:
    row = store._query("SELECT last_seen_at FROM daily_attendance WHERE user_id=? AND date=?",
                       (user_id, today))
    try:
        gap = (datetime.strptime(utils.now_ist(), "%H:%M:%S")
               - datetime.strptime(row[0][0], "%H:%M:%S")).total_seconds()
    except (IndexError, TypeError, ValueError):
        return False
    return 0 <= gap <= _ONLINE_SECONDS


@profile_bp.route("/api/profile", methods=["GET"])
@_signed_in
def get_profile(uid):
    target = request.args.get("u", "").strip() or uid
    people = store.active_people()
    if target not in people:
        return jsonify({"error": "No such teammate."}), 404
    today, cfg = utils.today_ist(), store.load_config()
    view = "own" if target == uid else "approver" if uid in store.APPROVERS else "public"
    settings = store.get_settings(target)
    level = store.level_for(store.total_xp(target), cfg)
    badges = store.badges(target, today)
    out = {"view": view, "viewer_id": uid, "viewer_is_approver": uid in store.APPROVERS,
           "user_id": target, "name": people[target]["name"], "role": people[target]["role"],
           "quote": settings["quote"], "photo": _photo_url(target, settings["photo"]),
           "online": _online(target, today)}
    if view == "public":
        out["level"] = {"level": level["level"], "name": level["name"]}
        out["badges"] = [{k: b[k] for k in ("code", "name", "description", "earned_on")}
                         for b in badges if b["earned"]]
        return jsonify(out)
    log = store.xp_log(target)
    for entry in log:
        entry["confirmed_by"] = people.get(entry["confirmed_by"], {}).get("name", entry["confirmed_by"])
    out.update(level=level, badges=badges, stats=profile_stats.stats(target, today),
               rank=store.month_rank(target, today), rewards=store.rewards(target, cfg),
               xp_log=log, launch_date=cfg.get("launch_date"),
               rules={k: cfg[k] for k in ("task_xp", "daily_task_cap", "confirm_days", "badge_xp")},
               levels=cfg["levels"])
    return jsonify(out)


@profile_bp.route("/api/profile/people", methods=["GET"])
@_signed_in
def people_list(uid):
    return jsonify({"people": [
        {"user_id": i, "name": p["name"], "role": p["role"],
         "photo": _photo_url(i, store.get_settings(i)["photo"])}
        for i, p in store.active_people().items()]})


@profile_bp.route("/api/profile/confirmations", methods=["GET"])
@_signed_in
def confirmations(uid):
    return jsonify({"items": store.confirm_queue(uid, utils.today_ist())})


@profile_bp.route("/api/profile/confirm", methods=["POST"])
@_signed_in
def confirm_task(uid):
    body = _body()
    owner, key = str(body.get("user_id") or ""), str(body.get("task_key") or "")
    action = body.get("action")
    if action == "confirm":
        return jsonify(store.confirm(uid, owner, key, utils.today_ist()))
    if action == "dismiss":
        store.dismiss(uid, owner, key, utils.today_ist())
        return jsonify({"success": True})
    return jsonify({"error": "action must be confirm or dismiss"}), 400


@profile_bp.route("/api/profile/quote", methods=["POST"])
@_signed_in
def save_quote(uid):
    return jsonify({"quote": store.set_quote(uid, _body().get("quote"))})


@profile_bp.route("/api/profile/photo", methods=["POST"])
@_signed_in
def save_photo(uid):
    # Refuse a huge upload before reading it into memory.
    if (request.content_length or 0) > store.MAX_PHOTO_BYTES + 64 * 1024:
        raise store.ProfileError("That photo is over 3 MB.", 413)
    file = request.files.get("photo")
    if not file:
        raise store.ProfileError("Choose a photo first.", 400)
    raw = file.read(store.MAX_PHOTO_BYTES + 1)
    return jsonify({"photo": store.save_photo(uid, raw, UPLOAD_DIR)})


@profile_bp.route("/api/profile/admin", methods=["GET"])
@_signed_in
def admin_queue(uid):
    _approver_only(uid)
    cfg = store.load_config()
    return jsonify({"eligible": [
        {"user_id": i, "name": p["name"], "level": r["level"], "title": r["title"]}
        for i, p in store.active_people().items() if i != uid
        for r in store.rewards(i, cfg) if r["state"] == "eligible"]})


@profile_bp.route("/api/profile/badges", methods=["POST"])
@_signed_in
def award(uid):
    _approver_only(uid)
    body = _body()
    store.award_badge(uid, str(body.get("user_id") or ""), str(body.get("code") or ""),
                      body.get("reason"), utils.today_ist())
    return jsonify({"success": True})


@profile_bp.route("/api/profile/xp/<int:event_id>/void", methods=["POST"])
@_signed_in
def void(uid, event_id):
    _approver_only(uid)
    store.void_xp(uid, event_id, _body().get("reason"))
    return jsonify({"success": True})


@profile_bp.route("/api/profile/rewards/decide", methods=["POST"])
@_signed_in
def decide(uid):
    _approver_only(uid)
    body = _body()
    level, approve = body.get("level"), body.get("approve")
    if type(level) is not int or type(approve) is not bool:
        return jsonify({"error": "level must be a number and approve true or false"}), 400
    store.decide_reward(uid, str(body.get("user_id") or ""), level, approve, utils.today_ist())
    return jsonify({"success": True})
