"""Day corrections (hr_edits.py): people ask for their own and Noorish approves;
Noorish can also change anyone's day directly.
Identity is the real session cookie."""
from __future__ import annotations

from flask import Blueprint, jsonify, request

import hr_edits
from routes.leave import _require_session

hr_edits_bp = Blueprint("hr_edits", __name__)


def _run(fn, *args):
    try:
        out = fn(*args)
    except PermissionError as exc:
        return jsonify({"error": str(exc)}), 403
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify({"success": True, **(out or {})})


@hr_edits_bp.route("/api/hr/people", methods=["GET"])
def hr_people():
    uid, err = _require_session()
    if err:
        return err
    if uid != hr_edits.EDITOR_ID:
        return jsonify({"error": "Only Noorish can see other calendars."}), 403
    return jsonify({"people": hr_edits.people()})


@hr_edits_bp.route("/api/hr/day", methods=["GET"])
def hr_day():
    uid, err = _require_session()
    if err:
        return err
    day = request.args.get("date", "")
    if not day:
        return jsonify({"error": "date required"}), 400
    person = request.args.get("person") if uid == hr_edits.EDITOR_ID else None
    return jsonify(hr_edits.day_state(person or uid, day))


@hr_edits_bp.route("/api/hr/edit", methods=["POST"])
def hr_edit():
    """Noorish changes the named person's day. Everyone else only asks for their own."""
    uid, err = _require_session()
    if err:
        return err
    body = request.get_json(silent=True) or {}
    if uid == hr_edits.EDITOR_ID:
        return _run(hr_edits.edit_for, uid, str(body.get("person") or uid), str(body.get("date", "")),
                    str(body.get("action", "")), body, str(body.get("reason", "")))
    return _run(hr_edits.request_change, uid, str(body.get("date", "")), str(body.get("action", "")),
                body, str(body.get("reason", "")))


@hr_edits_bp.route("/api/hr/requests", methods=["GET"])
def hr_requests():
    uid, err = _require_session()
    if err:
        return err
    approver = uid == hr_edits.EDITOR_ID
    return jsonify({"can_decide": approver,
                    "requests": hr_edits.pending_requests(None if approver else uid)})


@hr_edits_bp.route("/api/hr/requests/<int:request_id>/<verb>", methods=["POST"])
def hr_request_action(request_id, verb):
    uid, err = _require_session()
    if err:
        return err
    if verb == "cancel":
        return _run(hr_edits.cancel_request, uid, request_id)
    if verb not in ("approve", "reject"):
        return jsonify({"error": "Unknown action."}), 404
    note = str((request.get_json(silent=True) or {}).get("reason", ""))
    return _run(hr_edits.decide_request, uid, request_id, verb == "approve", note)
