"""
routes/org.py -- data for the "Who owns what" page (clients-map.html), reached from the
Daily Standup page.

  GET /api/org/overview             any logged-in employee
  PUT /api/org/clients/<client>     founders + Abhinav only (emp001, emp004, emp003)

Identity is always the real session cookie, never a body field.
The page shows, per client: service, DM / co-DM, who does the social media (kept as the
"Social media: ..." sentence in org_projects.notes), and live numbers read from the CRM
(posts this week, live, overdue, waiting for approval, risk). Live numbers are best-effort:
if the CRM can't be read the ownership part still comes back.
"""
from __future__ import annotations

import logging
import re

from flask import Blueprint, jsonify, request

from routes.leave import _session_user_id

logger = logging.getLogger(__name__)
org_bp = Blueprint("org", __name__)

EDITORS = ("emp001", "emp003", "emp004")   # Vidit, Abhinav, Kshitij


def _live_by_client() -> dict:
    """{org client name: live numbers}, {} if the CRM can't be read."""
    out: dict = {}
    try:
        import mgmt_views
        for g in mgmt_views._all_clients():
            proj = g.get("proj")
            if not proj:
                continue
            score, reasons = mgmt_views._risk_reasons(g)
            out[proj["client"]] = {
                "this_week": len(g["this_week"]), "live": len(g["live"]),
                "next_week": len(g["next_week"]), "overdue": len(g["overdue"]),
                "approvals": len(g["approvals"]), "open": len(g["open"]),
                "feedback": g["feedback_open"], "blockers": len(g["blockers"]),
                "risk": "red" if score >= 8 else ("amber" if score else "green"),
                "reasons": reasons[:3],
            }
    except Exception:
        logger.exception("org overview: live numbers failed")
    return out


def _social_names(notes: str, names: list) -> list:
    """People named in the 'Social media: ...' part of a client's notes."""
    n = notes or ""
    if "social media:" not in n.lower():
        return []
    tail = re.split(r"social media:", n, maxsplit=1, flags=re.I)[1]
    return [nm for nm in names if re.search(r"\b" + re.escape(nm) + r"\b", tail)]


@org_bp.get("/api/org/overview")
def org_overview():
    uid = _session_user_id()
    if not uid:
        return jsonify({"error": "login required"}), 401
    import org_profile
    people = org_profile.people()
    firsts = {re.split(r"[\s(]", p["name"])[0]: p for p in people}
    live = _live_by_client()
    clients = []
    for r in org_profile.projects():
        soc = _social_names(r["notes"], list(firsts))
        clients.append({
            "client": r["client"], "service": r["service_type"], "type": r["operating_type"],
            "dm": r["dm"], "co_dm": r["co_dm"], "performance": r["performance"],
            "notes": r["notes"], "social": soc, "live": live.get(r["client"]),
        })
    ppl = [{"name": p["name"], "first": re.split(r"[\s(]", p["name"])[0], "emp_id": p["emp_id"],
            "title": p["title"], "owns": p["owns"]} for p in people]
    return jsonify({"clients": clients, "people": ppl, "can_edit": uid in EDITORS,
                    "live": bool(live)})


@org_bp.delete("/api/org/clients/<path:client>")
def org_remove(client):
    """Remove a client from the ownership list only (the client and its tasks in the CRM stay)."""
    uid = _session_user_id()
    if not uid:
        return jsonify({"error": "login required"}), 401
    if uid not in EDITORS:
        return jsonify({"error": "only the founders and Abhinav can remove a client"}), 403
    from db import get_connection
    import org_profile
    org_profile._ensure()
    conn = get_connection()
    try:
        with conn:
            n = conn.execute("DELETE FROM org_projects WHERE client=?", (client,)).rowcount
    finally:
        conn.close()
    if not n:
        return jsonify({"error": "unknown client"}), 404
    logger.info("org: %s removed %s from the ownership list", uid, client)
    return jsonify({"success": True})


@org_bp.put("/api/org/clients/<path:client>")
def org_update(client):
    uid = _session_user_id()
    if not uid:
        return jsonify({"error": "login required"}), 401
    if uid not in EDITORS:
        return jsonify({"error": "only the founders and Abhinav can change owners"}), 403
    body = request.get_json(silent=True) or {}
    from db import get_connection
    import org_profile
    org_profile._ensure()

    def clip(k, n=200):
        v = body.get(k)
        return None if v is None else str(v).strip()[:n]

    dm, co_dm, notes = clip("dm", 80), clip("co_dm", 80), clip("notes", 400)
    if dm is not None and not dm:
        return jsonify({"error": "a client needs an owner (DM)"}), 400
    conn = get_connection()
    try:
        with conn:
            row = conn.execute("SELECT dm, co_dm, notes FROM org_projects WHERE client=?",
                               (client,)).fetchone()
            if not row:
                return jsonify({"error": "unknown client"}), 404
            conn.execute("UPDATE org_projects SET dm=?, co_dm=?, notes=? WHERE client=?",
                         (row[0] if dm is None else dm, row[1] if co_dm is None else co_dm,
                          row[2] if notes is None else notes, client))
    finally:
        conn.close()
    logger.info("org: %s updated %s", uid, client)
    return jsonify({"success": True})
