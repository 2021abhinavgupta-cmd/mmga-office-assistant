"""Alexa skill endpoint: talk to the Lumina assistant by voice.

POST /api/alexa                     -- Alexa's webhook (signature + skill id + timestamp checked)
GET  /api/alexa/interaction-model   -- the JSON to paste into the Alexa console (JSON Editor)

What you say goes to the SAME whatsapp_agent.handle_message() the WhatsApp bot
uses (same tools, data, memory, fast paths), as the linked employee. Alexa
only waits ~8 s, so a reply that isn't ready in WAIT_SECONDS is finished in
the background: Alexa says "give me a moment", the answer waits for "what's
the answer", and it is also sent to the person's WhatsApp. Anything too long
to read out is shortened and the full text goes to WhatsApp too.

Alexa gives no transcript of what was said, only intents + slots. A catch-all
AMAZON.SearchQuery slot needs a leading "carrier" word, and Alexa drops that
word from the slot value. So every carrier ("what", "show me", "add", "mere"
...) is its own intent and we put the word back in front of the slot text.
"""
from __future__ import annotations

import json
import logging
import os
import re
import threading
import time
from datetime import datetime, timezone

from flask import Blueprint, jsonify, request

import alexa_ctx
import alexa_link
import alexa_verify
from extensions import limiter

logger = logging.getLogger(__name__)

alexa_bp = Blueprint("alexa", __name__)

DEFAULT_SKILL_ID = "amzn1.ask.skill.412f64ef-efbb-4137-ae60-d08b9baa9f8e"
INVOCATION = "lumina"
WAIT_SECONDS = 7.0        # Alexa gives up at ~8 s; leave room for the round trip
MAX_SKEW_SECONDS = 150    # Amazon's rule for the request timestamp
SPEECH_MAX = 650          # characters read aloud before "the rest is on WhatsApp"
LIST_MAX = 5              # list lines read aloud before "and N more"

LAST: dict = {}           # last request / error, for /api/companion/alexa-status

# Carrier phrases. Each becomes intent Q_<slug> with the sample "<phrase> {q}";
# the phrase is put back in front of what Alexa heard.
CARRIERS = [
    "what", "what's", "whats", "who", "who's", "how", "how's", "when", "where", "why", "which",
    "is", "are", "am i", "do", "does", "did", "can", "can you", "could", "should", "will", "would",
    "have", "has", "tell me", "show me", "give me", "get me", "list", "read", "check", "find",
    "search", "look up", "add", "put", "create", "make", "mark", "set", "move", "delay", "postpone",
    "push", "reschedule", "assign", "hand over", "give", "remind", "send", "post", "message",
    "call", "approve", "reject", "cancel", "delete", "remove", "draft", "write", "summarise",
    "summarize", "explain", "help me", "i need", "i want", "i have", "i finished", "i've",
    "i'm", "i am", "we need", "please", "let's", "any", "anything", "my", "our", "the",
    "update", "plan", "compare", "suggest", "recommend", "calculate", "translate", "convert",
    "complete", "finish", "done with", "start", "open", "how many", "how much",
    "this is", "make this", "register this", "stop being", "your name is",
    # Hinglish (en-IN recognises these when spoken)
    "mere", "meri", "mera", "mujhe", "kya", "kaun", "kab", "kitne", "kitna", "kaise", "kahan",
    "aaj", "kal", "batao", "bata", "abhi", "humara", "hamara", "sab",
]
CARRIERS += ["tasks", "task", "clock in", "clock out", "sign in", "sign out", "status", "tell",
             "good morning", "hello", "hey", "now", "also", "just", "okay", "and", "so"]
CARRIERS += [   # Alexa limit: slots + intents <= 350 and each carrier costs 2, so keep CARRIERS <= ~168
    "brief me", "catch me up", "any update", "what about", "who all", "is there", "are there",
    "can i", "let me know", "notify", "schedule", "remember", "follow up",
]
try:   # team first names, so "Nupur's tasks" / "Nupur ne checkin kiya" are understood
    import utils as _u
    _bad = {"inactive", "disabled", "left", "removed", "archived", "former"}
    for _e in _u._load_employees().get("employees", []):
        if str(_e.get("status", "active")).strip().lower() in _bad:
            continue
        _n = re.sub(r"[^a-z]", "", str(_e.get("name", "")).split(" ")[0].lower())
        if len(_n) >= 3 and _n not in CARRIERS:
            CARRIERS += [_n, _n + "'s"]
except Exception:
    pass
ANSWER_SAMPLES = ["for the answer", "the answer", "give me the answer", "what's the answer",
                  "is it ready", "is my answer ready", "answer please", "for my answer",
                  "what did you find", "jawab", "jawab batao"]
CODE_SAMPLES = ["code {code}", "my code is {code}", "the code is {code}", "link code {code}",
                "link {code}", "code is {code}"]


def _slug(phrase: str) -> str:
    return "Q_" + re.sub(r"[^a-z]+", "_", phrase.lower()).strip("_")


_INTENT_PREFIX = {_slug(c): c for c in CARRIERS}

# Alexa often mishears Indian names ("Saurav" -> "sorrow"). Map common mishearings, then fall back
# to a close spelling match against the team's first names.
_HEARD_AS = {"sorrow": "saurav", "sourabh": "saurav", "sourav": "saurav", "saurabh": "saurav",
             "sarav": "saurav", "soru": "saurav", "laxmi": "lakshmi", "lucky": "lakshmi",
             "charu": "charulata", "nurish": "noorish", "nuris": "noorish", "shitij": "kshitij",
             "kshitiz": "kshitij", "swagat": "swagata", "sagata": "swagata", "nupoor": "nupur"}


def _team_firsts() -> list:
    try:
        import utils as _u
        bad = {"inactive", "disabled", "left", "removed", "archived", "former"}
        return [re.sub(r"[^a-z]", "", str(e.get("name", "")).split(" ")[0].lower())
                for e in _u._load_employees().get("employees", [])
                if str(e.get("status", "active")).strip().lower() not in bad]
    except Exception:
        return []


def _fix_names(text: str) -> str:
    import difflib
    names = [n for n in _team_firsts() if len(n) >= 4]

    def fix(m):
        w = m.group(0)
        base, suf = (w[:-2], "'s") if w.lower().endswith("'s") else (w, "")
        lw = base.lower()
        if lw in names or len(lw) < 4:
            return w
        hit = _HEARD_AS.get(lw)
        if not hit:
            c = difflib.get_close_matches(lw, names, n=1, cutoff=0.78)
            hit = c[0] if c else None
        return (hit.capitalize() + suf) if hit else w
    return re.sub(r"[A-Za-z]+(?:'s)?", fix, text)


def interaction_model() -> dict:
    intents = [{"name": "LinkIntent", "slots": [{"name": "code", "type": "AMAZON.NUMBER"}],
                "samples": CODE_SAMPLES},
               {"name": "AnswerIntent", "slots": [], "samples": ANSWER_SAMPLES}]
    for c in CARRIERS:
        intents.append({"name": _slug(c), "slots": [{"name": "q", "type": "AMAZON.SearchQuery"}],
                        "samples": [f"{c} {{q}}"]})
    for b in ("AMAZON.CancelIntent", "AMAZON.HelpIntent", "AMAZON.StopIntent",
              "AMAZON.NavigateHomeIntent", "AMAZON.FallbackIntent", "AMAZON.YesIntent",
              "AMAZON.NoIntent"):
        intents.append({"name": b, "samples": []})
    return {"interactionModel": {"languageModel": {
        "invocationName": INVOCATION, "intents": intents, "types": []}}}


@alexa_bp.route("/api/alexa/interaction-model", methods=["GET"])
def alexa_interaction_model():
    return jsonify(interaction_model())


# ---------- responses ----------------------------------------------------
def _resp(text: str, end: bool = False, reprompt: str | None = None, card: str | None = None) -> dict:
    out = {"version": "1.0", "response": {
        "outputSpeech": {"type": "PlainText", "text": (text or "")[:7900]},
        "shouldEndSession": bool(end)}}
    if reprompt and not end:
        out["response"]["reprompt"] = {"outputSpeech": {"type": "PlainText", "text": reprompt}}
    if card:
        out["response"]["card"] = {"type": "Simple", "title": "Lumina", "content": card[:7900]}
    return out


_EMOJI = re.compile("[\U0001F000-\U0001FAFF☀-➿️‍]")
_URL = re.compile(r"https?://\S+|www\.\S+")
_LIST_LINE = re.compile(r"^\s*(?:\d{1,3}[.)]|[-•*])\s+")


def to_speech(text: str) -> tuple[str, bool]:
    """(speakable text, shortened?) -- strips WhatsApp formatting, reads lists
    as short sentences and caps the length."""
    t = str(text or "")
    dropped_old = False
    if "(carried over from" in t:   # spoken answers give today's fresh items only, not old rollovers
        keep = []
        for l in t.splitlines():
            if "(carried over from" in l:
                dropped_old = True
            else:
                keep.append(l)
        t = "\n".join(keep)
        d = t.count("✅")
        n = d + t.count("❌")
        t = re.sub(r"\d+ done and \d+ to go", f"{d} done and {n - d} to go", t)
        t += "\nThe older carried over tasks are on WhatsApp."
    t = t.replace("✅", " done: ").replace("❌", " not done: ").replace("❗", "")
    t = re.sub(r"\s*\(carried over from [^)]*\)", "", t)   # written-list detail, noise when spoken
    t = _URL.sub("a link", t)
    t = _EMOJI.sub("", t)
    t = re.sub(r"[*_~`#>]", "", t)
    lines = [l.strip() for l in t.splitlines() if l.strip()]
    out, n_list, shortened = [], 0, False
    for l in lines:
        if _LIST_LINE.match(l):
            n_list += 1
            if n_list > LIST_MAX:
                continue
            l = _LIST_LINE.sub("", l)
        l = re.sub(r"\s+", " ", l).strip(" -:")
        if l and l[-1] not in ".!?:":
            l += "."
        out.append(l)
    if n_list > LIST_MAX:
        out.append(f"And {n_list - LIST_MAX} more.")
        shortened = True
    speech = re.sub(r"\s+", " ", " ".join(out)).strip()
    speech = re.sub(r"\s+([.,!?])", r"\1", speech).replace(":.", ".")
    if len(speech) > SPEECH_MAX:
        cut = speech[:SPEECH_MAX]
        dot = max(cut.rfind(". "), cut.rfind("? "), cut.rfind("! "))
        speech = cut[:dot + 1] if dot > 200 else cut.rsplit(" ", 1)[0] + "."
        shortened = True
    return speech or "Done.", (shortened or dropped_old)


# ---------- who is talking -----------------------------------------------
def _keys(body: dict) -> list:
    sysx = (body.get("context") or {}).get("System") or {}
    person = (sysx.get("person") or {}).get("personId")
    user = (sysx.get("user") or (body.get("session") or {}).get("user") or {}).get("userId")
    keys = []
    if person:
        keys.append("person:" + person)
    if user:
        keys.append("user:" + user)
    return keys


def _employee(emp_id: str | None) -> dict | None:
    if not emp_id:
        return None
    try:
        import utils
        for e in utils._load_employees().get("employees", []):
            if e.get("id") == emp_id:
                if str(e.get("status", "active")).strip().lower() in (
                        "inactive", "disabled", "left", "removed", "archived", "former"):
                    return None
                return e
    except Exception:
        logger.exception("alexa: employee lookup failed")
    return None


def _send_whatsapp(emp: dict, text: str) -> bool:
    try:
        import wa_outbox
        jid = wa_outbox.wa_jid(emp.get("whatsapp", ""))
        return bool(jid) and wa_outbox.enqueue(jid, text)
    except Exception:
        logger.exception("alexa: WhatsApp copy failed")
        return False


# ---------- asking the assistant -----------------------------------------
_ANSWER_Q = re.compile(r"^\s*(?:what'?s |what is |give me |for )?(?:the |my )?(?:answer|jawab)\b|"
                       r"^\s*is (?:it|my answer) ready|^\s*what did you find", re.I)
_NUMWORDS = {"zero": "0", "oh": "0", "one": "1", "two": "2", "three": "3", "four": "4", "five": "5",
             "six": "6", "seven": "7", "eight": "8", "nine": "9"}


def _digits_from(text: str) -> str:
    words = re.findall(r"[a-z]+|\d+", (text or "").lower())
    return "".join(_NUMWORDS.get(w, w if w.isdigit() else "") for w in words)


def _reply_text(r) -> str:
    if isinstance(r, dict):
        r = r.get("reply")
    return str(r or "").strip()


def _ask(emp: dict, text: str, deadline: float) -> dict:
    """Run the assistant; answer now if it's quick, else defer."""
    import whatsapp_agent
    phone = emp.get("whatsapp", "")
    if not re.sub(r"\D", "", phone or "") and not emp.get("office"):
        return _resp("Your WhatsApp number isn't set up in Lumina, so I can't look anything up for you.",
                     end=True)
    state = {"done": False, "deferred": False, "reply": ""}
    lock = threading.Lock()

    _ctx = alexa_ctx.get()

    def work():
        alexa_ctx.set(_ctx)
        try:
            reply = _reply_text(whatsapp_agent.handle_message(phone, text, channel="voice"))
        except Exception:
            logger.exception("alexa: assistant failed")
            reply = "Sorry, something went wrong on my side. Try again in a minute."
        with lock:
            state["reply"], state["done"] = reply, True
            deferred = state["deferred"]
        if deferred:
            alexa_link.finish_pending(emp["id"], reply)
            _send_whatsapp(emp, f"*Your Alexa question:* {text}\n\n{reply}")

    th = threading.Thread(target=work, daemon=True)
    th.start()
    th.join(max(0.5, deadline - time.time()))
    with lock:
        if not state["done"]:
            alexa_link.start_pending(emp["id"], text)   # before the worker can finish it
            state["deferred"] = True
            reply = None
        else:
            reply = state["reply"]
    if reply is None:
        LAST["deferred"] = LAST.get("deferred", 0) + 1
        return _resp("That needs a bit of thinking. Give me a moment, then say: what's the answer. "
                     "I'll also send it to your WhatsApp.",
                     reprompt="Say: what's the answer, when you're ready.")
    speech, short = to_speech(reply)
    if short and not emp.get("office"):
        _send_whatsapp(emp, f"*Your Alexa question:* {text}\n\n{reply}")
        speech += " The full answer is on your WhatsApp."
    return _resp(speech, reprompt="Anything else?", card=reply)


def _voice_brief(text: str) -> str:
    """Turn the written morning dashboard into sentences that sound natural
    when read aloud (no emoji/'0 urgent.' fragments, zero counts dropped)."""
    out = []
    for block in re.split(r"\n\s*\n", str(text or "").strip()):
        lines = [l.rstrip() for l in block.splitlines() if l.strip()]
        if not lines:
            continue
        head = lines[0].strip()
        body = [l.strip() for l in lines[1:]]
        items = [re.sub(r"[\[\]]", "", re.sub(r"^-\s+", "", b)).rstrip(". ") for b in body if b.startswith("- ")]
        more = [b for b in items if b.startswith("...and ")]
        items = [b for b in items if not b.startswith("...and ")]
        extra = f" And {more[0][7:]}." if more else ""
        low = head.lower()
        if low.startswith("good morning"):
            for l in lines[1:]:
                if l.lower().startswith("today:"):
                    out.append("Today is " + l.split(":", 1)[1].strip().lower() + ".")
            continue
        if low.startswith(("today's priorities", "your clients today")):
            nums = {k: 0 for k in ("urgent", "at risk", "on track")}
            for l in body:
                m = re.search(r"(\d+)\s+(urgent|at risk|on track)", l)
                if m:
                    nums[m.group(2)] = int(m.group(1))
            parts = [f"{v} {k}" for k, v in nums.items() if v]
            out.append(("Your clients: " + ", ".join(parts) + ".") if parts else "No client issues today.")
            for l in body:
                if l.lower().startswith("urgent:"):
                    out.append("Urgent ones: " + l.split(":", 1)[1].strip() + ".")
        elif low.startswith("your meetings"):
            ms = [b for b in body if b and b.lower() != "none today"]
            out.append(("Meetings today: " + ", ".join(ms) + ".") if ms else "No meetings today.")
        elif low.startswith("your decisions"):
            first_l = body[0] if body else ""
            if re.search(r"\d", first_l):
                out.append(first_l.replace("waiting", "waiting for your decision") + ".")
                if items:
                    out.append("; ".join(items[:3]) + "." + extra)
            else:
                out.append("No decisions waiting.")
        elif low.startswith("today's client deadlines"):
            n = int(re.sub(r"\D", "", body[0]) or 0) if body else 0
            out.append((f"{n} client deadline{'s' if n != 1 else ''} today: " + ", ".join(items) + "." + extra)
                       if n else "No client deadlines today.")
        elif low.startswith("blocked"):
            n = int(re.sub(r"\D", "", body[0]) or 0) if body else len(items)
            out.append((f"{n} blocked: " + "; ".join(items) + "." + extra) if n else "Nothing is blocked.")
        elif low.startswith("your standup"):
            todo = re.search(r"(\d+)\s+to do,\s*(\d+)\s+done", " ".join(body))
            if todo:
                out.append(f"Your standup: {todo.group(1)} to do, {todo.group(2)} done.")
            urg = _after(lines, "urgent:")
            if urg:
                out.append("Urgent: " + "; ".join(urg[:3]) + (f", and {len(urg) - 3} more" if len(urg) > 3 else "") + ".")
        elif low.startswith("on leave"):
            out.append("On leave today: " + ", ".join(body) + ".")
    return " ".join(out)


def _after(lines: list, marker: str) -> list:
    """Items ('- x') listed under a line equal to `marker` (until the next marker line)."""
    got, on = [], False
    for l in lines:
        s = l.strip()
        if s.lower() == marker:
            on = True
            continue
        if on:
            if s.startswith("- "):
                got.append(re.sub(r"\s*\(\d+ days?\)$", "", s[2:]))
            else:
                break
    return got


OFFICE_DEFAULT_NAME = "Human"   # the office profile's name; a leader can change it by voice: "your name is <name>"
_NAMEIT = re.compile(r"\b(?:your name is|call yourself|rename yourself(?: to)?|be called)\s+([A-Za-z]{2,20})\b", re.I)
_REG = re.compile(r"\b(?:this is|make this|set this|register this|use this)\b.*\b(?:as )?(?:the )?office\b", re.I)
_UNREG = re.compile(r"\b(?:not|stop being|remove|unregister)\b.*\boffice\b", re.I)


def _setting(key: str, default: str = "") -> str:
    try:
        from db import get_connection
        conn = get_connection()
        try:
            row = conn.execute("SELECT value FROM app_settings WHERE key=?", (key,)).fetchone()
        finally:
            conn.close()
        return row[0] if row and row[0] is not None else default
    except Exception:
        return default


def _set_setting(key: str, value: str) -> None:
    from db import get_connection
    conn = get_connection()
    try:
        with conn:
            conn.execute("INSERT INTO app_settings (key, value) VALUES (?, ?) "
                         "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))
    finally:
        conn.close()


def _office_devices() -> list:
    try:
        v = json.loads(_setting("alexa_office_devices", "[]"))
        return [str(x) for x in v] if isinstance(v, list) else []
    except Exception:
        return []


def office_name() -> str:
    return _setting("alexa_office_name", "").strip() or OFFICE_DEFAULT_NAME


def _office_register(emp: dict, text: str, device_id: str) -> dict | None:
    """A leader says 'this is the office device' to make this Echo the shared
    admin device (or 'this is not the office device' to undo it)."""
    nm = _NAMEIT.search(text or "")
    if nm and device_id in _office_devices():
        if emp.get("id") not in OFFICE_NAMERS:
            return _resp("Only a leader can rename me.", end=True)
        _set_setting("alexa_office_name", nm.group(1).capitalize())
        return _resp(f"Okay, call me {nm.group(1).capitalize()}.", reprompt="What do you need?")
    if not device_id or not (_REG.search(text or "") or _UNREG.search(text or "")):
        return None
    if emp.get("id") not in OFFICE_NAMERS:
        return _resp("Only a leader can set the office device.", end=True)
    devs = [d for d in _office_devices() if d != device_id]
    if _UNREG.search(text or ""):
        _set_setting("alexa_office_devices", json.dumps(devs))
        return _resp("Okay, this is no longer the office device.", end=True)
    _set_setting("alexa_office_devices", json.dumps(devs + [device_id]))
    return _resp(f"Done. This is now the office device. I'm {office_name()}, the office assistant. "
                 "Anyone can talk to me here.", reprompt="What do you need?")


def _launch_brief(emp: dict, first: str, office: bool = False) -> dict | None:
    """First 'open Lumina' of the day on a weekday: read the person's morning
    dashboard (built in code, no model, so it is instant). The session stays
    open for follow-ups. Later launches just greet. Never raises."""
    try:
        from datetime import datetime as _dt, timezone as _tz, timedelta as _td
        from db import get_connection
        from utils import today_ist
        if _dt.now(_tz(_td(hours=5, minutes=30))).weekday() >= 5:
            return None
        key = f"alexa_brief_{today_ist()}_{'office' if office else emp['id']}"
        conn = get_connection()
        try:
            claimed = conn.execute("INSERT OR IGNORE INTO app_settings (key, value) VALUES (?, '1')",
                                   (key,)).rowcount
            conn.commit()
        finally:
            conn.close()
        if not claimed:
            return None
        import morning_dash
        # office device: the founders' overview (no one person's own standup)
        text = morning_dash.build({"id": "emp001", "name": "team"} if office else emp)
        if not text:
            return None
        speech, short = to_speech(_voice_brief(text) or text)
        if short and not office:
            _send_whatsapp(emp, text)
            speech += " The full dashboard is on your WhatsApp."
        hello = (f"Good morning, this is {office_name()}, your office assistant. " if office
                 else f"Good morning {first}. ")
        return _resp(hello + speech + " What next?",
                     reprompt="Ask me anything, or say stop.", card=text)
    except Exception:
        logger.exception("alexa: launch brief failed")
        return None


# ---------- office check-in by voice ---------------------------------------
# The office Alexa is linked to a leader. Anyone can walk up and say
# "check in Nupur" / "I'm Nupur, check me in"; only leaders may name others.
OFFICE_NAMERS = {"emp001", "emp003", "emp004", "office"}
_CHECK = re.compile(r"\b(?:check(?:ing)?[ -]?(in|out)|clock(?:ing)?[ -]?(in|out)|sign(?:ing)?[ -]?(in|out)|"
                    r"check\s+\w+\s+(in|out))\b", re.I)


def _active_people() -> list:
    try:
        import utils
        bad = {"inactive", "disabled", "left", "removed", "archived", "former"}
        return [e for e in utils._load_employees().get("employees", [])
                if str(e.get("status", "active")).strip().lower() not in bad]
    except Exception:
        logger.exception("alexa: roster failed")
        return []


def _office_attendance(emp: dict, text: str) -> dict | None:
    """Handle a spoken check-in/out. Returns a response, or None if it isn't one."""
    m = _CHECK.search(text or "")
    if not m:
        return None
    # a QUESTION about check-ins ("what time did Nupur check in on Monday") is a
    # lookup, never an action
    if re.match(r"^\s*(?:what|when|who|did|does|is|are|has|have|how|which|why|where|do|was|were)\b",
                text or "", re.I) or re.search(r"\b(?:time|timing|yesterday|monday|tuesday|wednesday|"
                                                 r"thursday|friday|saturday|sunday|last|kiya|ne|hua|gaya)\b",
                                                 text or "", re.I):
        return None
    direction = next((g for g in m.groups() if g), "").lower()
    low = (text or "").lower()
    if re.search(r"\b(everyone|everybody|all of us|the team)\b", low):
        return _resp("I check people in one at a time. Say check in, then the person's name.",
                     reprompt="Say check in, then a name.")
    people = _active_people()
    named = [p for p in people
             if re.search(r"\b" + re.escape(str(p.get("name", "")).split(" ")[0].lower()) + r"\b", low)
             and str(p.get("name", "")).strip()]
    me = emp.get("id")
    if not named:
        named = [p for p in people if p.get("id") == me] or named
    if any(p.get("id") != me for p in named) and me not in OFFICE_NAMERS:
        return _resp("I can only check you in from your own linked Alexa.", end=True)
    if not named:
        return _resp("Who is it? Say check in, then your name, for example: check in Nupur.",
                     reprompt="Say check in, then a name.")
    done, held = [], []
    try:
        from routes.attendance import _attendance_checkin, _attendance_checkout, missing_blockers
        for p in named:
            if direction == "in":
                _attendance_checkin(p["id"])
                done.append(str(p["name"]).split(" ")[0])
            else:
                if missing_blockers(p["id"]):
                    held.append(str(p["name"]).split(" ")[0])
                else:
                    _attendance_checkout(p["id"])
                    from routes.attendance import notify_checkout
                    notify_checkout(p["id"])
                    done.append(str(p["name"]).split(" ")[0])
    except Exception:
        logger.exception("alexa: office attendance failed")
        return _resp("Sorry, I couldn't update attendance just now.", end=True)
    verb = "checked in" if direction == "in" else "checked out"
    parts = []
    if done:
        parts.append(f"{' and '.join(done)} {'is' if len(done) == 1 else 'are'} {verb}.")
    if held:
        parts.append(f"{' and '.join(held)} can't check out yet, blockers are missing. Answer on WhatsApp.")
    return _resp(" ".join(parts), reprompt="Anything else?")


def _collect(emp: dict) -> dict:
    p = alexa_link.get_pending(emp["id"])
    if not p:
        return _resp("Nothing is waiting for you right now. What do you need?",
                     reprompt="What do you need?")
    if p["status"] != "done":
        return _resp("Still working on it. Ask again in a few seconds.",
                     reprompt="Say: what's the answer.")
    alexa_link.clear_pending(emp["id"])
    speech, short = to_speech(p["answer"])
    if short:
        speech += " The full answer is on your WhatsApp."
    return _resp(speech, reprompt="Anything else?", card=p["answer"])


_HOW_TO_LINK = ("I don't know who you are yet. On WhatsApp, send: link my alexa, to the Lumina bot. "
                "It gives you a six digit code. Then say: code, and the six digits, one by one.")
_HELP = ("You can say things like: what's on my standup, add shoot edit to my standup, mark the reel "
         "done, what's happening with Mellow, what needs my approval, summarise the group, or ask me "
         "anything. For a long question I'll say give me a moment, then you say: what's the answer.")


def _do_link(keys: list, code: str) -> dict:
    if not keys:
        return _resp("I couldn't read your Alexa account, so I can't link it.", end=True)
    status, emp_id = alexa_link.link(keys[0], code)
    if status == "locked":
        return _resp("Too many wrong codes. Please wait an hour and get a new code on WhatsApp.", end=True)
    if status != "ok":
        return _resp("That code didn't work. Codes last ten minutes. Send link my alexa on WhatsApp "
                     "for a new one, then say: code, and the six digits.",
                     reprompt="Say: code, and the six digits.")
    emp = _employee(emp_id) or {}
    return _resp(f"Done, you're linked as {emp.get('name', 'you')}. What do you need?",
                 reprompt="What do you need?")


# ---------- the webhook ----------------------------------------------------
def _skill_id() -> str:
    return os.getenv("ALEXA_SKILL_ID", "").strip() or DEFAULT_SKILL_ID


def _apl_document() -> dict:
    """Echo Show screen: orange header, then the answer one line per row
    (headings in orange, list items with a bullet), scrollable by touch."""
    return {"type": "APL", "version": "2024.3", "mainTemplate": {"parameters": ["payload"], "items": [
        {"type": "Container", "width": "100vw", "height": "100vh", "paddingLeft": "5vw",
         "paddingRight": "5vw", "paddingTop": "3vh", "paddingBottom": "2vh",
         "items": [
             {"type": "Container", "direction": "row", "alignItems": "center", "items": [
                 {"type": "Frame", "width": "1.2vh", "height": "6vh", "backgroundColor": "#f97316",
                  "borderRadius": "0.6vh"},
                 {"type": "Text", "text": "${payload.title}", "color": "#f97316", "fontSize": "5.5vh",
                  "fontWeight": "700", "paddingLeft": "2vw"}]},
             {"type": "Sequence", "height": "76vh", "paddingTop": "2vh", "data": "${payload.lines}",
              "items": [{"type": "Text",
                         "text": "${data.b ? '•  ' + data.t : data.t}",
                         "color": "${data.h ? '#f97316' : '#ececf1'}",
                         "fontSize": "${data.h ? '4.6vh' : '4vh'}",
                         "fontWeight": "${data.h ? '700' : '400'}",
                         "paddingTop": "${data.h ? '1.6vh' : '0.6vh'}"}]},
             {"type": "Text", "text": "Say: Alexa, ask Lumina ...", "color": "#7c7c88", "fontSize": "2.8vh"}]}]}}


def _apl_lines(card: str) -> list:
    """Split an answer into display rows: heading (was *bold*), bullet, or plain."""
    rows = []
    for raw in str(card or "").splitlines():
        s = raw.strip()
        if not s:
            continue
        head = bool(re.match(r"^\*[^*]+\*:?$", s)) or s.endswith(":")
        bullet = bool(re.match(r"^(?:\d{1,3}[.)]|[-•*])\s+", s))
        s = re.sub(r"^(?:\d{1,3}[.)]|[-•*])\s+", "", s)
        s = s.replace("✅", "Done:").replace("❌", "Not done:")
        s = re.sub(r"[*_~`#]", "", s).strip()
        if s:
            rows.append({"t": s[:180], "h": head, "b": bullet and not head})
    return rows[:60]


def _decorate(body: dict, resp):
    """Echo Show: show the answer on screen. Reminder permission: ask for it in
    the Alexa app. Both only when the device/state calls for it."""
    try:
        data = resp.get_json(silent=True)
        if not isinstance(data, dict) or "response" not in data:
            return resp
        r = data["response"]
        ctx = alexa_ctx.get() or {}
        card = (r.get("card") or {}).get("content")
        if card and ctx.get("apl"):
            r["directives"] = [{"type": "Alexa.Presentation.APL.RenderDocument", "token": "lumina",
                                "document": _apl_document(),
                                "datasources": {"payload": {"title": "Lumina",
                                                            "lines": _apl_lines(card)}}}]
        if ctx.get("need_reminder_permission"):
            # ask for the Reminders permission BY VOICE (Alexa runs the consent
            # dialogue, then sends Connections.Response which we handle below)
            r.setdefault("directives", []).append({
                "type": "Connections.SendRequest", "name": "AskFor", "token": "reminders",
                "payload": {"@type": "AskForPermissionsConsentRequest", "@version": "1",
                            "permissionScope": alexa_ctx.REMINDER_PERMISSION}})
            r["shouldEndSession"] = True
            r.pop("reprompt", None)
        return jsonify(data)
    except Exception:
        logger.exception("alexa: decorate failed")
        return resp


@alexa_bp.route("/api/alexa", methods=["POST"])
@limiter.limit("60 per minute")
def alexa_webhook():
    ctx = {}
    try:
        b = json.loads((request.get_data(cache=True) or b"{}").decode("utf-8"))
        sysx = (b.get("context") or {}).get("System") or {}
        ctx = {"api_endpoint": sysx.get("apiEndpoint"), "api_token": sysx.get("apiAccessToken"),
               "device_id": (sysx.get("device") or {}).get("deviceId"),
               "apl": "Alexa.Presentation.APL" in ((sysx.get("device") or {}).get("supportedInterfaces") or {})}
    except Exception:
        pass
    alexa_ctx.set(ctx)
    return _decorate({}, _alexa_inner())


def _alexa_inner():
    started = time.time()
    raw = request.get_data(cache=True) or b""
    ok, why = alexa_verify.verify(request.headers, raw)
    if not ok:
        LAST.update(error=f"rejected: {why}", at=datetime.now(timezone.utc).isoformat())
        logger.warning("alexa: request rejected (%s)", why)
        return jsonify({"error": "bad request"}), 400
    try:
        body = json.loads(raw.decode("utf-8"))
    except Exception:
        return jsonify({"error": "bad json"}), 400
    app_id = (((body.get("session") or {}).get("application") or {}).get("applicationId")
              or (((body.get("context") or {}).get("System") or {}).get("application") or {}).get("applicationId"))
    if app_id != _skill_id():
        LAST.update(error=f"rejected: wrong skill id {app_id}", at=datetime.now(timezone.utc).isoformat())
        return jsonify({"error": "wrong skill"}), 400
    req = body.get("request") or {}
    try:
        ts = datetime.fromisoformat(str(req.get("timestamp", "")).replace("Z", "+00:00"))
        if abs((datetime.now(timezone.utc) - ts).total_seconds()) > MAX_SKEW_SECONDS:
            raise ValueError("stale")
    except Exception:
        LAST.update(error="rejected: timestamp too old or missing", at=datetime.now(timezone.utc).isoformat())
        return jsonify({"error": "stale request"}), 400

    rtype = req.get("type", "")
    intent = (req.get("intent") or {}).get("name", "")
    LAST.update(at=datetime.now(timezone.utc).isoformat(), type=rtype, intent=intent, error=None)
    if rtype == "SessionEndedRequest":
        if req.get("error"):
            LAST["error"] = f"session ended: {req.get('error')}"
        return jsonify({"version": "1.0", "response": {}})

    if rtype == "Connections.Response":
        status = str(((req.get("payload") or {}).get("status")) or "").upper()
        if status == "ACCEPTED":
            return jsonify(_resp("Reminders are on. Say the reminder again and I'll set it.",
                                 reprompt="What should I remind you about?"))
        return jsonify(_resp("Okay, I won't set reminders on this device. They'll still come on WhatsApp.",
                             end=True))

    keys = _keys(body)
    emp = _employee(alexa_link.employee_for(keys))
    slots = (req.get("intent") or {}).get("slots") or {}

    if rtype == "IntentRequest" and intent == "LinkIntent":
        return jsonify(_do_link(keys, (slots.get("code") or {}).get("value", "")))
    if rtype == "IntentRequest" and intent in ("AMAZON.StopIntent", "AMAZON.CancelIntent"):
        return jsonify(_resp("Okay, bye.", end=True))
    if not emp:
        if rtype == "IntentRequest" and intent in _INTENT_PREFIX:
            heard = (slots.get("q") or {}).get("value", "")
            said = f"{_INTENT_PREFIX[intent]} {heard}"
            if re.search(r"\bcode\b", said, re.I) and len(_digits_from(heard)) >= 6:
                return jsonify(_do_link(keys, _digits_from(heard)[-6:]))
        return jsonify(_resp(_HOW_TO_LINK, reprompt="Say: code, and the six digits."))

    first = str(emp.get("name") or "").split(" ")[0] or "there"
    device_id = ((((body.get("context") or {}).get("System") or {}).get("device") or {}).get("deviceId")) or ""
    office = bool(device_id) and device_id in _office_devices() and emp.get("id") in OFFICE_NAMERS
    if office:
        c = alexa_ctx.get()
        if c is not None:
            c["office_name"] = office_name()
        # the office has its own admin profile (not any one person)
        emp = {"id": "office", "name": office_name(), "whatsapp": "office-admin", "office": True}
        first = emp["name"]
    if rtype == "LaunchRequest":
        brief = _launch_brief(emp, first, office=office)
        if brief:
            return jsonify(brief)
        if office:
            return jsonify(_resp(f"Hi, {office_name()} here. What do you need?",
                                 reprompt="Ask me anything about the office."))
        return jsonify(_resp(f"Hi {first}, what do you need?",
                             reprompt="You can say: what are my tasks, or ask me anything."))
    if rtype != "IntentRequest":
        return jsonify(_resp("Sorry, I didn't get that.", reprompt="What do you need?"))
    if intent in ("AMAZON.HelpIntent", "AMAZON.NavigateHomeIntent"):
        return jsonify(_resp(_HELP, reprompt="What do you need?"))
    if intent == "AMAZON.FallbackIntent":
        return jsonify(_resp("Sorry, I didn't catch that. Start with words like what, show me, add, or "
                             "tell me.", reprompt="What do you need?"))
    if intent == "AnswerIntent":
        return jsonify(_collect(emp))

    deadline = started + WAIT_SECONDS
    if intent == "AMAZON.YesIntent":
        return jsonify(_ask(emp, "yes", deadline))
    if intent == "AMAZON.NoIntent":
        return jsonify(_ask(emp, "no", deadline))
    if intent in _INTENT_PREFIX:
        heard = (slots.get("q") or {}).get("value", "").strip()
        text = _fix_names(f"{_INTENT_PREFIX[intent]} {heard}".strip())
        if _ANSWER_Q.search(text) and alexa_link.get_pending(emp["id"]):
            return jsonify(_collect(emp))
        reg = _office_register(emp, text, device_id)
        if reg is not None:
            return jsonify(reg)
        att = _office_attendance(emp, text)
        if att is not None:
            return jsonify(att)
        out = _ask(emp, text, deadline)
        LAST["took_s"] = round(time.time() - started, 1)
        return jsonify(out)
    return jsonify(_resp("Sorry, I didn't get that.", reprompt="What do you need?"))
