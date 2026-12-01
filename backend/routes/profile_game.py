"""
My Profile game layer API. Identity is the real session cookie, as in routes/profile.py.

Routes:
  GET  /api/profile/game?u=    raid, feed, frame, title, kudos, week strip
  POST /api/profile/kudos      {to, tag}
  POST /api/profile/title      {title}
"""
from __future__ import annotations

from flask import Blueprint, jsonify, request

import profile_game as game
import profile_store as store
import utils
from routes.profile import _body, _signed_in

profile_game_bp = Blueprint("profile_game", __name__)


def _view(uid: str, target: str) -> str:
    return "own" if target == uid else "approver" if uid in store.APPROVERS else "public"


@profile_game_bp.route("/api/profile/game", methods=["GET"])
@_signed_in
def get_game(uid):
    target = request.args.get("u", "").strip() or uid
    if target not in store.active_people():
        return jsonify({"error": "No such teammate."}), 404
    store.sync_all(utils.today_ist())
    return jsonify(game.game(uid, target, _view(uid, target), utils.today_ist()))


@profile_game_bp.route("/api/profile/kudos", methods=["POST"])
@_signed_in
def send_kudos(uid):
    body = _body()
    return jsonify(game.give_kudos(uid, str(body.get("to") or ""), str(body.get("tag") or ""),
                                   utils.today_ist()))


@profile_game_bp.route("/api/profile/title", methods=["POST"])
@_signed_in
def pick_title(uid):
    today = utils.today_ist()
    level = store.level_for(store.total_xp(uid), store.load_config())["level"]
    unlocked = game.unlocked_titles(level, store.badges(uid, today))
    return jsonify({"title": game.set_title(uid, _body().get("title"), unlocked)})
