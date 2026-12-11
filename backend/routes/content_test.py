"""Content-writing test: the timed, no-paste questionnaire (frontend/content-test.html).

A candidate fills it in on the public page; when it ends (or the page is closed
part-way) the answers are stored here and sent as WhatsApp messages to the leads
who review it (Kshitij and Noorish by default) as an emailed Excel sheet.

  POST /api/content-test              public; one submission per run_id
  GET  /api/content-test-submissions  employee session; list of stored results
"""
import json
import logging
import os
import re
import secrets
import threading

from flask import Blueprint, jsonify, request

import db
from db import get_connection
from extensions import limiter

logger = logging.getLogger(__name__)
content_test_bp = Blueprint("content_test", __name__)

DEFAULT_RECIPIENTS = ["emp004", "emp009"]   # Kshitij, Noorish
MAX_BODY_CHARS = 200_000
RESUME_MAX_BYTES = 5 * 1024 * 1024
_RESUME_TYPES = {".pdf": (b"%PDF",), ".docx": (b"PK\x03\x04",), ".doc": (b"\xd0\xcf\x11\xe0",)}
_RESUME_ID = re.compile(r"^[0-9a-f]{32}\.(pdf|docx|doc)$")
CHUNK = 3400
# the boss's review copy (/mmga-proof-review): image questions only, never stored or emailed
REVIEW_FORM_ID = "content_writing_test_review"
# the communication designer test (/mmga-design): a person reads it, so it is not scored and the candidate sees no result
DESIGNER_FORM_ID = "communication_designer_test"
DESIGNER_REVIEW_FORM_ID = "communication_designer_test_review"   # /mmga-design-review: never stored or emailed
_STATUS_LABEL = {
    "answered": "answered",
    "timed-out": "time ran out (kept what was typed)",
    "skipped-tab": "SKIPPED: left the tab",
    "skipped-time": "skipped: time ran out, nothing typed",
    "skipped-blank": "skipped: nothing typed",
    "skipped-left": "not reached: page was closed or reloaded",
    "left-page": "page closed or reloaded during this question (kept what was typed)",
}


def _ensure():
    conn = get_connection()
    with conn:
        conn.execute("""CREATE TABLE IF NOT EXISTS content_test_submissions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            run_id TEXT UNIQUE,
            form_id TEXT,
            candidate_name TEXT NOT NULL,
            email TEXT NOT NULL,
            answers_json TEXT NOT NULL,
            meta_json TEXT,
            partial INTEGER DEFAULT 0,
            submitted_at TEXT DEFAULT CURRENT_TIMESTAMP
        )""")
        for col in ("result_json TEXT", "portfolio_url TEXT", "resume_file TEXT", "resume_name TEXT"):
            try:
                conn.execute("ALTER TABLE content_test_submissions ADD COLUMN " + col)
            except Exception:
                pass                               # column already there
    conn.close()


def _score_and_save(sub_id, answers, meta):
    """Score a stored test (AI when configured, length estimate otherwise), keep the result, return it."""
    import content_test_key as key
    result = key.score_submission(answers, meta)
    if sub_id:
        try:
            conn = get_connection()
            with conn:
                conn.execute("UPDATE content_test_submissions SET result_json=? WHERE id=?", (json.dumps(result), sub_id))
            conn.close()
        except Exception:
            logger.exception("content_test: could not save the result")
    return result


def _recipients():
    ids = list(DEFAULT_RECIPIENTS)
    try:
        conn = get_connection()
        row = conn.execute("SELECT value FROM app_settings WHERE key='content_test_recipient_ids'").fetchone()
        conn.close()
        if row and row[0]:
            ids = [x.strip() for x in str(row[0]).replace(",", " ").split() if x.strip()]
    except Exception:
        logger.debug("content_test: recipient lookup failed", exc_info=True)
    return ids


def _resume_dir():
    d = os.path.join(os.path.dirname(os.path.abspath(db.DB_PATH)), "content_test_resumes")
    os.makedirs(d, exist_ok=True)
    return d


def _clean_url(v):
    """A portfolio link: http(s) only, no spaces. Returns '' when it is not usable."""
    u = str(v or "").strip()[:300]
    if u and not re.match(r"^https?://", u, re.I):
        u = "https://" + u
    return u if re.match(r"^https?://[^\s/]+\.[^\s/]+", u, re.I) else ""


@content_test_bp.route("/api/content-test-resume", methods=["POST"])
@limiter.limit("10 per minute")
def upload_content_test_resume():
    """Public: a candidate uploads a resume (pdf/doc/docx, up to 5 MB). Returns an id to send with the test."""
    f = request.files.get("resume")
    if not f or not f.filename:
        return jsonify({"success": False, "error": "Choose a file"}), 400
    ext = os.path.splitext(f.filename)[1].lower()
    if ext not in _RESUME_TYPES:
        return jsonify({"success": False, "error": "Resume must be a PDF, DOC or DOCX file"}), 400
    data = f.read(RESUME_MAX_BYTES + 1)
    if len(data) > RESUME_MAX_BYTES:
        return jsonify({"success": False, "error": "Resume must be 5 MB or smaller"}), 413
    if not any(data.startswith(m) for m in _RESUME_TYPES[ext]):
        return jsonify({"success": False, "error": "That file does not look like a real " + ext[1:].upper()}), 400
    rid = secrets.token_hex(16) + ext
    with open(os.path.join(_resume_dir(), rid), "wb") as out:
        out.write(data)
    return jsonify({"success": True, "resume_id": rid, "name": _clean(os.path.basename(f.filename), 120)})


_IMG_SIGS = {".jpg": (b"\xff\xd8\xff",), ".jpeg": (b"\xff\xd8\xff",), ".png": (b"\x89PNG",),
             ".gif": (b"GIF8",), ".webp": (b"RIFF",)}
_IMG_ID = re.compile(r"^[0-9a-f]{32}\.(jpg|jpeg|png|gif|webp)$")
IMAGE_MAX_BYTES = 30 * 1024 * 1024


def _image_dir():
    d = os.path.join(os.path.dirname(os.path.abspath(db.DB_PATH)), "content_test_images")
    os.makedirs(d, exist_ok=True)
    return d


@content_test_bp.route("/api/content-test-image", methods=["POST"])
@limiter.limit("20 per minute")
def upload_content_test_image():
    """Public: a candidate uploads a picture (jpg/png/webp/gif, up to 30 MB) as an answer. Returns its address."""
    f = request.files.get("image")
    if not f or not f.filename:
        return jsonify({"success": False, "error": "Choose a picture"}), 400
    ext = os.path.splitext(f.filename)[1].lower()
    if ext not in _IMG_SIGS:
        return jsonify({"success": False, "error": "Picture must be a JPG, PNG, WEBP or GIF file"}), 400
    data = f.read(IMAGE_MAX_BYTES + 1)
    if len(data) > IMAGE_MAX_BYTES:
        return jsonify({"success": False, "error": "Picture must be 30 MB or smaller"}), 413
    if not any(data.startswith(m) for m in _IMG_SIGS[ext]) or (ext == ".webp" and data[8:12] != b"WEBP"):
        return jsonify({"success": False, "error": "That file does not look like a real " + ext[1:].upper()}), 400
    iid = secrets.token_hex(16) + ext
    with open(os.path.join(_image_dir(), iid), "wb") as out:
        out.write(data)
    return jsonify({"success": True, "url": "/api/content-test-image/" + iid, "name": _clean(os.path.basename(f.filename), 120)})


@content_test_bp.route("/api/content-test-image/<iid>", methods=["GET"])
def get_content_test_image(iid):
    """The uploaded picture; the address is an unguessable id, so the reviewers' link opens without a login."""
    from flask import send_from_directory, abort
    if not _IMG_ID.match(iid):
        abort(404)
    return send_from_directory(_image_dir(), iid)


def _clean(v, n):
    return re.sub(r"\s+", " ", str(v or "")).strip()[:n]


def build_messages(name, email, attempt, answers, meta, partial):
    """The report, split into WhatsApp-sized messages."""
    qs = (meta or {}).get("questions") or []
    answered = sum(1 for q in qs if q.get("status") in ("answered", "timed-out"))
    tabs = sum(1 for q in qs if q.get("status") == "skipped-tab")
    pastes = sum(int(q.get("pastes") or 0) for q in qs)
    used = sum(int(q.get("used") or 0) for q in qs)
    head = [f"*Content writing test: {name}*", f"Email: {email}"]
    if attempt > 1:
        head.append(f"Attempt number {attempt} for this email")
    head.append(f"Answered {answered} of {len(qs)} | left the tab {tabs} time(s) | paste/copy attempts {pastes} | "
                f"time used {used // 60}m {used % 60}s")
    if partial:
        head.append(f"INCOMPLETE: {(meta or {}).get('reason') or 'the page was closed before the end'}")
    blocks = ["\n".join(head)]
    for i, q in enumerate(qs, 1):
        text = str((answers or {}).get(q.get("id"), "") or "").strip() or "(no answer)"
        st = _STATUS_LABEL.get(q.get("status"), q.get("status") or "")
        extra = f", paste attempts {q.get('pastes')}" if q.get("pastes") else ""
        blocks.append(f"*{i}. {q.get('label') or q.get('id')}*\n[{st}; {q.get('used', 0)}s of {q.get('seconds', 0)}s{extra}]\n{text}")
    out, cur = [], ""
    for b in blocks:
        while len(b) > CHUNK:               # one huge answer: cut on a space
            cut = b.rfind(" ", 0, CHUNK) or CHUNK
            piece, b = b[:cut], b[cut:].lstrip()
            if cur:
                out.append(cur); cur = ""
            out.append(piece)
        if cur and len(cur) + len(b) + 2 > CHUNK:
            out.append(cur); cur = ""
        cur = f"{cur}\n\n{b}" if cur else b
    if cur:
        out.append(cur)
    n = len(out)
    return [f"({i}/{n})\n{m}" if n > 1 else m for i, m in enumerate(out, 1)]


XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def build_xlsx(name, email, attempt, answers, meta, partial, result=None, form_id=None):
    """One workbook: a summary block, then one row per question."""
    designer = form_id == DESIGNER_FORM_ID
    import io
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

    qs = (meta or {}).get("questions") or []
    wb = Workbook()
    ws = wb.active
    ws.title = "Test result"
    orange = PatternFill("solid", fgColor="FF6A00")
    side = Side(style="thin", color="D9D9D9")
    box = Border(left=side, right=side, top=side, bottom=side)
    wrap = Alignment(wrap_text=True, vertical="top")
    answered = sum(1 for q in qs if q.get("status") in ("answered", "timed-out", "left-page"))
    tabs = sum(1 for q in qs if q.get("status") == "skipped-tab")
    pastes = sum(int(q.get("pastes") or 0) for q in qs)
    used = sum(int(q.get("used") or 0) for q in qs)

    import content_test_key as key
    by_id = {q.get("id"): q for q in qs}
    a_pts = sum(key.auto_points(i, (by_id.get(i) or {}).get("fields")) or 0 for i in key.A_KEY)
    wpm, acc = key.typing_speed((answers or {}).get("Q0"), (by_id.get("Q0") or {}).get("used"))
    c4 = key.auto_points("C4", (by_id.get("C4") or {}).get("fields"))

    ws.merge_cells("A1:K1")
    ws["A1"] = f"{'Communication designer test' if designer else 'Content writing test'}: {name}"
    ws["A1"].font = Font(bold=True, size=15, color="FFFFFF")
    ws["A1"].fill = orange
    ws.row_dimensions[1].height = 28
    res_rows = []
    if result:
        pc = lambda x: f"{round((x or 0) * 100)}%"
        src = {"ai": "scored by AI against the rubric", "ai+estimate": "partly scored by AI, partly estimated from length",
               "estimate": "estimated from answer length only (AI was not available)"}.get(result.get("source"), "")
        res_rows = [("RESULT", f"{result.get('score')} / 100 â€” {result.get('verdict')}"),
                    ("Why", result.get("reason")),
                    ("Pillars", f"Attitude {pc(result.get('att'))} Â· Personality {pc(result.get('pers'))} Â· Script {pc(result.get('script'))} Â· "
                                f"Ideas {pc(result.get('ideas'))} Â· Execution {pc(result.get('exec'))} Â· Skill {pc(result.get('skill'))}"),
                    ("How it was scored", f"{src}. A person should confirm before deciding.")]
    common = [("Email", email), ("Attempt", attempt),
              ("Answered", f"{answered} of {len(qs)}"),
              ("Times left the tab", tabs), ("Paste / copy attempts", pastes),
              ("Time used", f"{used // 60}m {used % 60}s")]
    typing = ("Typing speed (Q0)", "n/a" if wpm is None else f"{wpm} words per minute, {acc}% accurate")
    finished = ("Finished", "Incomplete: " + ((meta or {}).get("reason") or "page was closed") if partial else "Yes, submitted")
    if designer:
        info = common + [typing,
                         ("How to read it", "Nothing is scored automatically. Each row has a 'what to look for' note; read the answers against it. "
                                            "A person decides."), finished]
    else:
        info = res_rows + common + [
            ("Attitude (Section A, automatic)", f"{a_pts} of 15 = {round(a_pts / 15 * 100)}%  (below 60% is a no-hire on attitude)"),
            ("C4 hook pick, automatic", "n/a" if c4 is None else f"{c4} of 2 (the reason needs a person: 0 or 1)"),
            typing,
            ("How to score the rest", "Sections B and C need a person. " + key.SCALE), finished]
    eye = key.eye_score(by_id)
    if eye:
        info.insert(-2, ("Eye test (image picks, automatic)", "{} of {} marks (not part of the score)".format(*eye)))
    r = 2
    for k, v in info:
        ws.cell(r, 1, k).font = Font(bold=True)
        ws.merge_cells(start_row=r, start_column=2, end_row=r, end_column=11)
        ws.cell(r, 2, v)
        if k == "RESULT":
            ws.cell(r, 1).font = Font(bold=True, size=13, color="FF6A00")
            ws.cell(r, 2).font = Font(bold=True, size=13)
        r += 1
    r += 1
    heads = ["#", "Question", "Status", "Seconds allowed", "Seconds used", "Paste attempts", "Answer", "Auto points", "Rubric (for the scorer)",
             "Suggested score", "Why"]
    for c, t in enumerate(heads, 1):
        cell = ws.cell(r, c, t)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1A1A1F")
        cell.alignment = Alignment(vertical="center", wrap_text=True)
        cell.border = box
    r += 1
    for i, q in enumerate(qs, 1):
        text = str((answers or {}).get(q.get("id"), "") or "").strip()
        row = [i, q.get("label") or q.get("id"), _STATUS_LABEL.get(q.get("status"), q.get("status") or ""),
               q.get("seconds", 0), q.get("used", 0), q.get("pastes", 0), text or "(no answer)",
               ("" if key.auto_points(q.get("id"), q.get("fields")) is None else key.auto_points(q.get("id"), q.get("fields"))),
               key.RUBRIC.get(q.get("id"), ""),
               ((result or {}).get("scores", {}).get(q.get("id")) or {}).get("s", ""),
               ((result or {}).get("scores", {}).get(q.get("id")) or {}).get("why", "")]
        for c, v in enumerate(row, 1):
            cell = ws.cell(r, c, v)
            cell.alignment = wrap
            cell.border = box
        if q.get("status") == "skipped-tab":
            ws.cell(r, 3).font = Font(bold=True, color="D92D20")
        ws.row_dimensions[r].height = max(30, min(400, 15 * (1 + len(text) // 70 + text.count("\n"))))
        r += 1
    for col, w in zip("ABCDEFGHIJK", (5, 42, 30, 12, 12, 12, 80, 10, 55, 12, 40)):
        ws.column_dimensions[col].width = w
    if designer:
        try:
            import banner_render
            banner_render.add_sheet(wb, (by_id.get("L1") or {}).get("fields"), name)
        except Exception:
            pass
    try:
        _add_answer_key_sheet(wb, qs)
    except Exception:
        logger.exception("content_test: answer key sheet failed")
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _taste_file(img):
    d = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "frontend", "taste")
    for ext in (".jpg", ".png", ".jpeg"):
        if img and os.path.isfile(os.path.join(d, img + ext)):
            return os.path.join(d, img + ext)
    return None


def _thumb(path, width=170):
    import io
    from PIL import Image
    from openpyxl.drawing.image import Image as XLImage
    im = Image.open(path).convert("RGB")
    im = im.resize((width, max(1, int(im.size[1] * width / im.size[0]))), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "PNG")
    buf.seek(0)
    x = XLImage(buf)
    x.width, x.height = im.size
    return x


def _add_answer_key_sheet(wb, qs):
    """A separate 'Answer key' sheet: for every image question, what they picked next to the best pick."""
    import content_test_key as key
    rows = key.image_rows(qs)
    if not rows:
        return
    from openpyxl.styles import Font, PatternFill, Alignment
    ws = wb.create_sheet("Answer key")
    ws["A1"] = "Image questions: what they picked and the answer key"
    ws["A1"].font = Font(bold=True, size=13)
    heads = ["Question", "Their pick", "Marks", "Best pick (key)", "Marks for each image"]
    for c, t in enumerate(heads, 1):
        cell = ws.cell(3, c, t)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1A1A1F")
    r = 4
    for row in rows:
        picks = [p for p in str(row["pick"] or "").split(",") if p]
        ws.cell(r, 1, "{}: {}".format(row["id"], row["label"])).alignment = Alignment(wrap_text=True, vertical="top")
        ws.cell(r, 2, "(nothing picked)" if not picks else ("" if len(picks) == 1 else ", ".join(picks)))
        if row["max"] is None:
            ws.cell(r, 3, "no key")
        else:
            ws.cell(r, 3, "{} of {}".format(row["marks"], row["max"]))
        ws.cell(r, 5, "  ".join("{}={}".format(k, v) for k, v in sorted(row["marks_by_image"].items(), key=lambda kv: -kv[1])))
        ws.cell(r, 5).alignment = Alignment(wrap_text=True, vertical="top")
        if picks:
            p = _taste_file(picks[0])
            if p and len(picks) == 1:
                ws.add_image(_thumb(p), "B%d" % r)
            elif len(picks) > 1:
                ws.cell(r, 2).alignment = Alignment(wrap_text=True, vertical="top")
        if row["best"]:
            p = _taste_file(row["best"])
            ws.cell(r, 4, row["best"])
            ws.cell(r, 4).alignment = Alignment(vertical="bottom")
            if p:
                ws.add_image(_thumb(p), "D%d" % r)
        ws.row_dimensions[r].height = 140
        r += 1
    for col, w in zip("ABCDE", (46, 28, 12, 28, 44)):
        ws.column_dimensions[col].width = w


def safe_name(name):
    base = re.sub(r"[^A-Za-z0-9]+", "_", name or "candidate").strip("_") or "candidate"
    return f"Content_test_{base[:40]}.xlsx"


def notify(name, email, attempt, answers, meta, partial, sub_id=None, result=None, portfolio="", resume_id="", resume_name="",
           form_id=None):
    """Score the test, keep the result, email the result sheet to the reviewers (no WhatsApp, no client mail)."""
    designer = form_id == DESIGNER_FORM_ID
    label = "Communication designer test" if designer else "Content writing test"
    try:
        if result is None and not designer:
            try:
                result = _score_and_save(sub_id, answers, meta)
            except Exception:
                logger.exception("content_test: scoring failed")
        import mailer
        to = [e for e in (mailer.email_for(i) for i in _recipients()) if e]
        if not to:
            logger.warning("content_test: no reviewer email addresses")
            return
        data = build_xlsx(name, email, attempt, answers, meta, partial, result, form_id)
        qs = (meta or {}).get("questions") or []
        done = sum(1 for q in qs if q.get("status") in ("answered", "timed-out", "left-page"))
        tabs = sum(1 for q in qs if q.get("status") == "skipped-tab")
        pastes = sum(int(q.get("pastes") or 0) for q in qs)
        body = (f"{name} has taken the {label.lower()}.\n\n"
                + (f"RESULT: {result.get('score')} / 100 â€” {result.get('verdict')}\n{result.get('reason')}\n\n" if result else "")
                + f"Email: {email}\n"
                + (f"Portfolio: {portfolio}\n" if portfolio else "")
                + ("Resume: attached\n" if resume_id else "")
                + f"Attempt: {attempt}\n"
                f"Answered: {done} of {len(qs)}\n"
                f"Left the tab: {tabs} time(s)\n"
                f"Paste / copy attempts: {pastes}\n"
                + (f"\nINCOMPLETE: {(meta or {}).get('reason') or 'the page was closed before the end'}\n" if partial else "")
                + "\nThe full answers are in the attached Excel sheet.")
        atts = [(safe_name(name), data, XLSX_MIME)]
        if resume_id and _RESUME_ID.match(resume_id):
            try:
                with open(os.path.join(_resume_dir(), resume_id), "rb") as fh:
                    atts.append((resume_name or ("Resume" + os.path.splitext(resume_id)[1]),
                                 fh.read(), "application/octet-stream"))
            except Exception:
                logger.warning("content_test: could not attach resume %s", resume_id)
        mailer.send(to, f"{label}: {name}" + (" (incomplete)" if partial else ""), body,
                    reply_to=email, from_name="Lumina", attachments=atts)
        logger.info("content_test: emailed result for %s to %s", name, to)
    except Exception:
        logger.exception("content_test: notify failed")


def _candidate_view(result, answers, meta):
    """What the candidate may see: score, verdict, pillars, per-question points and notes (no rubrics)."""
    import content_test_key as key
    qs = {q.get("id"): q for q in ((meta or {}).get("questions") or [])}
    auto = {}
    for qid in list(key.A_KEY) + ["C4"]:
        v = key.auto_points(qid, (qs.get(qid) or {}).get("fields"))
        if v is not None:
            auto[qid] = v
    q0 = qs.get("Q0") or {}
    wpm, acc = key.typing_speed((answers or {}).get("Q0"), q0.get("used"))
    return {"score": result.get("score"), "advance": result.get("advance"), "verdict": result.get("verdict"),
            "reason": result.get("reason"), "gate": result.get("gate"), "source": result.get("source"),
            "pillars": {k: result.get(k) for k in ("att", "pers", "script", "ideas", "exec", "skill")},
            "scores": result.get("scores") or {}, "auto": auto, "typing": {"wpm": wpm, "acc": acc},
            "pass_mark": key.PASS_MARK, "fit": key.fit(result)}


@content_test_bp.route("/api/content-test-check", methods=["GET"])
def check_content_test_email():
    """Has this email already taken the test? Only a yes/no is returned."""
    email = _clean(request.args.get("email"), 160)
    form_id = _clean(request.args.get("form_id"), 60) or "content_writing_test"
    if not email or "@" not in email:
        return jsonify({"taken": False})
    _ensure()
    conn = get_connection()
    try:
        row = conn.execute("SELECT 1 FROM content_test_submissions WHERE lower(email)=lower(?) AND form_id=?",
                           (email, form_id)).fetchone()
    finally:
        conn.close()
    return jsonify({"taken": bool(row)})


@content_test_bp.route("/api/content-test", methods=["POST"])
def submit_content_test():
    try:
        raw = request.get_data(cache=True) or b""
        if len(raw) > MAX_BODY_CHARS * 2:
            return jsonify({"success": False, "error": "Submission too large"}), 413
        data = json.loads(raw.decode("utf-8", "replace") or "{}")
        name, email = _clean(data.get("name"), 120), _clean(data.get("email"), 160)
        run_id = _clean(data.get("run_id"), 64)
        if not name or not email or "@" not in email:
            return jsonify({"success": False, "error": "Name and a valid email are required"}), 400
        answers = {str(k)[:40]: str(v or "")[:20000] for k, v in (data.get("answers") or {}).items()}
        meta = data.get("meta") or {}
        if not isinstance(meta, dict):
            meta = {}
        partial = bool(data.get("partial"))
        form_id = _clean(data.get("form_id"), 60) or "content_writing_test"
        portfolio = _clean_url(data.get("portfolio_url"))
        resume_id = str(data.get("resume_id") or "")
        if not _RESUME_ID.match(resume_id) or not os.path.isfile(os.path.join(_resume_dir(), resume_id)):
            resume_id = ""
        resume_name = _clean(data.get("resume_name"), 120) if resume_id else ""
        if not resume_id and not portfolio:
            return jsonify({"success": False, "error": "Add your resume or a portfolio link"}), 400
        if form_id in (REVIEW_FORM_ID, DESIGNER_REVIEW_FORM_ID):
            import content_test_key as key
            eye = key.eye_score({q.get("id"): q for q in meta.get("questions") or []})
            return jsonify({"success": True, "eye": "{} of {}".format(*eye) if eye else ""})
        _ensure()
        conn = get_connection()
        try:
            if run_id and conn.execute("SELECT 1 FROM content_test_submissions WHERE run_id=?", (run_id,)).fetchone():
                return jsonify({"success": True, "duplicate": True})
            # one test per email: a second run with the same email is refused (the same run may save again, handled above)
            if conn.execute("SELECT 1 FROM content_test_submissions WHERE lower(email)=lower(?) AND form_id=?",
                            (email, form_id)).fetchone():
                return jsonify({"success": False, "taken": True, "error": "This email has already taken the test."}), 409
            attempt = conn.execute(
                "SELECT COUNT(*) FROM content_test_submissions WHERE lower(email)=lower(?) AND form_id=?",
                (email, form_id)).fetchone()[0] + 1
            with conn:
                cur = conn.execute(
                    "INSERT INTO content_test_submissions (run_id, form_id, candidate_name, email, answers_json, meta_json, partial, "
                    "portfolio_url, resume_file, resume_name) VALUES (?,?,?,?,?,?,?,?,?,?)",
                    (run_id or None, form_id, name, email, json.dumps(answers), json.dumps(meta), 1 if partial else 0,
                     portfolio, resume_id, resume_name))
                sub_id = cur.lastrowid
        finally:
            conn.close()
        # a finished test is scored now so the candidate can see the result; the reviewers get the sheet in the background
        result = None
        if not partial and form_id != DESIGNER_FORM_ID:
            try:
                result = _score_and_save(sub_id, answers, meta)
            except Exception:
                logger.exception("content_test: scoring failed")
        threading.Thread(target=notify, args=(name, email, attempt, answers, meta, partial, sub_id, result, portfolio, resume_id, resume_name, form_id),
                         daemon=True).start()
        out = {"success": True}
        if result:
            out["result"] = _candidate_view(result, answers, meta)
        return jsonify(out)
    except Exception:
        logger.exception("content_test submit failed")
        return jsonify({"success": False, "error": "Could not save the test"}), 500


@content_test_bp.route("/api/content-test-submissions", methods=["GET"])
def list_content_test_submissions():
    from routes.auth import _verify_session
    if not _verify_session(request.cookies.get("session_token", "")):
        return jsonify({"error": "Unauthorized"}), 403
    _ensure()
    conn = get_connection()
    rows = conn.execute("SELECT id, form_id, candidate_name, email, answers_json, meta_json, partial, submitted_at, result_json, portfolio_url, resume_name "
                        "FROM content_test_submissions ORDER BY id DESC").fetchall()
    conn.close()
    import content_test_key as key
    out = []
    for r in rows:
        meta = json.loads(r[5] or "{}")
        answers = json.loads(r[4] or "{}")
        qs = meta.get("questions") or []
        by_id = {q.get("id"): q for q in qs}
        for q in qs:                                   # points and rubric are added here, never stored
            q["auto_points"] = key.auto_points(q.get("id"), q.get("fields"))
            q["rubric"] = key.RUBRIC.get(q.get("id"), "")
        a_pts = sum(key.auto_points(i, (by_id.get(i) or {}).get("fields")) or 0 for i in key.A_KEY)
        wpm, acc = key.typing_speed(answers.get("Q0"), (by_id.get("Q0") or {}).get("used"))
        summary = {"attitude_points": a_pts, "attitude_pct": round(a_pts / 15 * 100),
                   "c4_points": key.auto_points("C4", (by_id.get("C4") or {}).get("fields")),
                   "wpm": wpm, "accuracy": acc,
                   "answered": sum(1 for q in qs if q.get("status") in ("answered", "timed-out", "left-page")),
                   "total": len(qs),
                   "tab_leaves": sum(1 for q in qs if q.get("status") == "skipped-tab"),
                   "pastes": sum(int(q.get("pastes") or 0) for q in qs)}
        try:
            result = json.loads(r[8]) if r[8] else None
            if result:
                import content_test_key as key
                result["fit"] = key.fit(result)
        except Exception:
            result = None
        for q in qs:
            q["suggested"] = ((result or {}).get("scores", {}).get(q.get("id")) or {}).get("s")
            q["why"] = ((result or {}).get("scores", {}).get(q.get("id")) or {}).get("why", "")
        out.append({"id": r[0], "form_id": r[1], "name": r[2], "email": r[3], "answers": answers,
                    "meta": meta, "partial": bool(r[6]), "submitted_at": r[7], "summary": summary, "result": result,
                    "portfolio_url": r[9] or "", "resume_name": r[10] or "",
                    "image_answers": key.image_rows(qs)})
    return jsonify({"success": True, "submissions": out})


@content_test_bp.route("/api/content-test-submissions/<int:sub_id>/score", methods=["POST"])
def score_content_test(sub_id):
    """(Re)score one stored test now: use it when the AI was down at submit time."""
    from routes.auth import _verify_session
    if not _verify_session(request.cookies.get("session_token", "")):
        return jsonify({"error": "Unauthorized"}), 403
    _ensure()
    conn = get_connection()
    row = conn.execute("SELECT answers_json, meta_json FROM content_test_submissions WHERE id=?", (sub_id,)).fetchone()
    conn.close()
    if not row:
        return jsonify({"error": "Not found"}), 404
    result = _score_and_save(sub_id, json.loads(row[0] or "{}"), json.loads(row[1] or "{}"))
    return jsonify({"success": True, "result": result})


@content_test_bp.route("/api/content-test-submissions/<int:sub_id>/xlsx", methods=["GET"])
def download_content_test_xlsx(sub_id):
    from flask import Response
    from routes.auth import _verify_session
    if not _verify_session(request.cookies.get("session_token", "")):
        return jsonify({"error": "Unauthorized"}), 403
    _ensure()
    conn = get_connection()
    row = conn.execute("SELECT candidate_name, email, answers_json, meta_json, partial, form_id, result_json FROM content_test_submissions WHERE id=?", (sub_id,)).fetchone()
    if not row:
        conn.close()
        return jsonify({"error": "Not found"}), 404
    attempt = conn.execute("SELECT COUNT(*) FROM content_test_submissions WHERE lower(email)=lower(?) AND form_id=? AND id<=?",
                           (row[1], row[5], sub_id)).fetchone()[0]
    conn.close()
    try:
        saved = json.loads(row[6]) if row[6] else None
    except Exception:
        saved = None
    data = build_xlsx(row[0], row[1], attempt, json.loads(row[2] or "{}"), json.loads(row[3] or "{}"), bool(row[4]), saved, row[5])
    return Response(data, mimetype=XLSX_MIME,
                    headers={"Content-Disposition": f"attachment;filename={safe_name(row[0])}"})


@content_test_bp.route("/api/content-test-submissions/<int:sub_id>/banner.png", methods=["GET"])
def content_test_banner(sub_id):
    """The banner a designer candidate composed (question L1), drawn on the server. ?ref=1 gives the finished banner."""
    from flask import Response
    from routes.auth import _verify_session
    if not _verify_session(request.cookies.get("session_token", "")):
        return jsonify({"error": "Unauthorized"}), 403
    import banner_render
    if request.args.get("ref"):
        data = banner_render.reference_png(1000)
    else:
        _ensure()
        conn = get_connection()
        row = conn.execute("SELECT meta_json FROM content_test_submissions WHERE id=?", (sub_id,)).fetchone()
        conn.close()
        data = None
        if row:
            for q in (json.loads(row[0] or "{}").get("questions") or []):
                if q.get("id") == "L1":
                    layout = banner_render.parse_layout((q.get("fields") or {}).get("layout"))
                    if layout:
                        data = banner_render.render_png(layout, 0.6)
    if not data:
        return jsonify({"error": "No banner"}), 404
    return Response(data, mimetype="image/png", headers={"Cache-Control": "private, max-age=300"})


@content_test_bp.route("/api/content-test-submissions/<int:sub_id>/resume", methods=["GET"])
def download_content_test_resume(sub_id):
    from flask import Response
    from routes.auth import _verify_session
    if not _verify_session(request.cookies.get("session_token", "")):
        return jsonify({"error": "Unauthorized"}), 403
    _ensure()
    conn = get_connection()
    row = conn.execute("SELECT resume_file, resume_name FROM content_test_submissions WHERE id=?", (sub_id,)).fetchone()
    conn.close()
    if not row or not row[0] or not _RESUME_ID.match(row[0]):
        return jsonify({"error": "No resume"}), 404
    path = os.path.join(_resume_dir(), row[0])
    if not os.path.isfile(path):
        return jsonify({"error": "File missing"}), 404
    with open(path, "rb") as fh:
        body = fh.read()
    name = re.sub(r"[^A-Za-z0-9._ -]", "_", row[1] or row[0])
    return Response(body, mimetype="application/octet-stream",
                    headers={"Content-Disposition": 'attachment;filename="' + name + '"'})
