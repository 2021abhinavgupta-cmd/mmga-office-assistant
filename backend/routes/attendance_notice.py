"""Next-day attendance reminder cards (backend/attendance_notice.py). A person's
identity is always the session cookie, never a request field. The companion
route is a token-gated dry run: it sends and records nothing."""
from __future__ import annotations

from flask import Blueprint, jsonify

import attendance_notice
from routes.companion import _auth_ok
from routes.leave import _require_session

attendance_notice_bp = Blueprint("attendance_notice", __name__)


@attendance_notice_bp.route("/api/attendance-notices", methods=["GET"])
def notices_list():
    uid, err = _require_session()
    if err:
        return err
    return jsonify({"notices": attendance_notice.pending_for(uid)})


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
