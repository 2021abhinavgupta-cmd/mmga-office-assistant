"""Noorish's day corrections (hr_edits.py). Identity is the real session cookie."""
from __future__ import annotations

from flask import Blueprint, jsonify, request

import hr_edits
from routes.leave import _require_session

hr_edits_bp = Blueprint("hr_edits", __name__)


def _require_editor():
    uid, err = _require_session()
    if not err and uid != hr_edits.EDITOR_ID:
        err = (jsonify({"error": "Only Noorish can edit attendance."}), 403)
    return uid, err


@hr_edits_bp.route("/api/hr/people", methods=["GET"])
def hr_people():
    uid, err = _require_editor()
    if err:
        return err
    return jsonify({"people": hr_edits.people()})


@hr_edits_bp.route("/api/hr/day", methods=["GET"])
def hr_day():
    uid, err = _require_editor()
    if err:
        return err
    person, day = request.args.get("person", ""), request.args.get("date", "")
    if not person or not day:
        return jsonify({"error": "person and date required"}), 400
    return jsonify(hr_edits.day_state(person, day))


@hr_edits_bp.route("/api/hr/edit", methods=["POST"])
def hr_edit():
    uid, err = _require_editor()
    if err:
        return err
    body = request.get_json(silent=True) or {}
    try:
        out = hr_edits.apply_edit(uid, str(body.get("person", "")), str(body.get("date", "")),
                                  str(body.get("action", "")), body, str(body.get("reason", "")))
    except PermissionError as exc:
        return jsonify({"error": str(exc)}), 403
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify({"success": True, **out})
