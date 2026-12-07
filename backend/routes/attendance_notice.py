"""Next-day attendance reminder cards (backend/attendance_notice.py). A person's
identity is always the session cookie, never a request field. The companion
route is a token-gated dry run: it sends and records nothing."""
from __future__ import annotations

import logging

from flask import Blueprint, jsonify

import attendance_notice
import late_rule
from routes.companion import _auth_ok
from routes.leave import _require_session

logger = logging.getLogger(__name__)
attendance_notice_bp = Blueprint("attendance_notice", __name__)


@attendance_notice_bp.route("/api/attendance-notices", methods=["GET"])
def notices_list():
    uid, err = _require_session()
    if err:
        return err
    try:
        late = late_rule.pending_for(uid)
    except Exception:
        logger.exception("late cards failed")
        late = []
    return jsonify({"notices": late + attendance_notice.pending_for(uid)})


@attendance_notice_bp.route("/api/late-notices/<int:notice_id>/seen", methods=["POST"])
def late_seen(notice_id: int):
    uid, err = _require_session()
    if err:
        return err
    ok = late_rule.dismiss(uid, notice_id)
    return jsonify({"success": ok}), (200 if ok else 404)


@attendance_notice_bp.route("/api/attendance-notices/<int:notice_id>/seen", methods=["POST"])
def notices_seen(notice_id: int):
    uid, err = _require_session()
    if err:
        return err
    ok = attendance_notice.dismiss(uid, notice_id)
    return jsonify({"success": ok}), (200 if ok else 404)


@attendance_notice_bp.route("/api/companion/attendance-notices", methods=["GET"])
def notices_preview():
    if not _auth_ok():
        return jsonify({"error": "unauthorized"}), 401
    return jsonify(attendance_notice.preview())
