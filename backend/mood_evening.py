"""Evening mood check-in (17:30 IST on): the popup switches to the evening slot and
everyone who checked in today gets a WhatsApp asking how they feel. They can answer
on the popup or by replying to the WhatsApp with a mood word (and an optional reason)."""
import logging
import re

logger = logging.getLogger(__name__)

START = "17:30"
ASK_UNTIL = "19:30"          # last time the WhatsApp ask is sent
MOODS = ("awesome", "happy", "mid", "sad", "stressed")
_ALIASES = {"great": "awesome", "amazing": "awesome", "good": "happy", "fine": "mid", "ok": "mid",
            "okay": "mid", "meh": "mid", "average": "mid", "tired": "stressed", "bad": "sad",
            "down": "sad", "stress": "stressed"}


def _now():
    import week_digest
    return week_digest._ist_now()


def evening_open(now=None) -> bool:
    now = now or _now()
    return now.strftime("%H:%M") >= START


def ensure_table(conn):
    conn.execute("CREATE TABLE IF NOT EXISTS daily_mood_evening ("
                 "user_id TEXT NOT NULL, date TEXT NOT NULL, mood TEXT NOT NULL, "
                 "reason TEXT DEFAULT '', created_at TEXT, PRIMARY KEY (user_id, date))")


def get(user_id, date_str):
    from db import get_connection
    conn = get_connection()
    try:
        ensure_table(conn)
        return conn.execute("SELECT mood, COALESCE(reason,'') FROM daily_mood_evening "
                            "WHERE user_id=? AND date=?", (user_id, date_str)).fetchone()
    finally:
        conn.close()


def save(user_id, date_str, mood, reason, stamp):
    """Upsert; returns the previous (mood, reason) or None."""
    from db import get_connection
    conn = get_connection()
    try:
        ensure_table(conn)
        prev = conn.execute("SELECT mood, COALESCE(reason,'') FROM daily_mood_evening "
                            "WHERE user_id=? AND date=?", (user_id, date_str)).fetchone()
        conn.execute("INSERT INTO daily_mood_evening (user_id, date, mood, reason, created_at) VALUES (?,?,?,?,?) "
                     "ON CONFLICT(user_id, date) DO UPDATE SET mood=excluded.mood, reason=excluded.reason",
                     (user_id, date_str, mood, reason, str(stamp)))
        conn.commit()
        return prev
    finally:
        conn.close()


def _claim(uid, day):
    from db import get_connection
    conn = get_connection()
    try:
        n = conn.execute("INSERT OR IGNORE INTO app_settings (key, value) VALUES (?, '1')",
                         (f"mood_ask_{day}_{uid}",)).rowcount
        conn.commit()
        return bool(n)
    finally:
        conn.close()


def _release(uid, day):
    from db import get_connection
    conn = get_connection()
    try:
        conn.execute("DELETE FROM app_settings WHERE key=?", (f"mood_ask_{day}_{uid}",))
        conn.commit()
    finally:
        conn.close()


ASK_TEXT = ("*How are you feeling right now?*\n\nReply with one word: awesome, happy, mid, sad or stressed "
            "(add a reason if you like, e.g. \"stressed - deadline\"), or tap your mood in Lumina.")


def run_daily(now=None) -> dict:
    """Scheduler tick: from 17:30 IST on a working day, ask everyone who checked in."""
    res = {"sent": 0}
    try:
        now = now or _now()
        hm = now.strftime("%H:%M")
        if not (START <= hm < ASK_UNTIL) or now.weekday() >= 5:
            return res
        day = now.date().isoformat()
        import wa_outbox, leave_store
        from utils import _load_employees
        from db import get_connection
        away = leave_store.on_leave_ids(day)
        conn = get_connection()
        try:
            checked = {r[0] for r in conn.execute(
                "SELECT user_id FROM daily_attendance WHERE date=? AND COALESCE(checkin_time,'')<>''", (day,))}
        finally:
            conn.close()
        for e in _load_employees().get("employees", []):
            uid = e.get("id")
            if str(e.get("status", "active")).strip().lower() in wa_outbox._INACTIVE:
                continue
            if uid not in checked or uid in away or get(uid, day):
                continue
            jid = wa_outbox.wa_jid(e.get("whatsapp", ""))
            if not jid or not _claim(uid, day):
                continue
            if wa_outbox.enqueue(jid, ASK_TEXT):
                res["sent"] += 1
            else:
                _release(uid, day)
    except Exception:
        logger.exception("mood_evening run failed")
    return res


def try_reply(user_id, text):
    """If this WhatsApp message is an answer to today's evening ask, save it and return a
    reply; otherwise None. Only acts after the ask went out and nothing is saved yet."""
    try:
        t = " ".join(str(text or "").lower().split())
        if not t or len(t) > 200:
            return None
        m = re.match(r"^[\W_]*([a-z]+)\b[\s\-:,.!]*(.*)$", t)
        if not m:
            return None
        word = _ALIASES.get(m.group(1), m.group(1))
        if word not in MOODS:
            return None
        day = _now().date().isoformat()
        from db import get_connection
        conn = get_connection()
        try:
            asked = conn.execute("SELECT 1 FROM app_settings WHERE key=?", (f"mood_ask_{day}_{user_id}",)).fetchone()
        finally:
            conn.close()
        if not asked or get(user_id, day):
            return None
        reason = m.group(2).strip()[:300]
        from utils import now_ist
        save(user_id, day, word, reason, now_ist())
        try:
            from routes.mood import _tell_hr
            _tell_hr(user_id, word, None, reason, slot="evening")
        except Exception:
            logger.exception("mood_evening: telling HR failed")
        return f"Thanks, noted: {word}." + (" Hope tomorrow is better." if word in ("sad", "stressed") else "")
    except Exception:
        logger.exception("mood_evening try_reply failed")
        return None
