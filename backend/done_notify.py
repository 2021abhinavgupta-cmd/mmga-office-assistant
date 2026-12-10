"""Tell Vidit and Kshitij (private WhatsApp) when someone ticks standup tasks done.

Ticks are queued, and a sweep sends ONE message per person once they have
been quiet for GAP_MINUTES, so several ticks close together go out as a single
list. Un-ticking a task removes it from the queue."""
import logging
from datetime import datetime, timezone

logger = logging.getLogger(__name__)

RECIPIENTS = ("emp001", "emp004")   # Vidit, Kshitij
GAP_MINUTES = 3


def _conn():
    from db import get_connection
    conn = get_connection()
    conn.execute("CREATE TABLE IF NOT EXISTS done_notify_pending ("
                 "task_id INTEGER PRIMARY KEY, user_id TEXT, title TEXT, ts TEXT)")
    return conn


def _now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def queue_done(task_id, user_id, title):
    try:
        if not user_id or not title:
            return
        conn = _conn()
        try:
            conn.execute("INSERT OR REPLACE INTO done_notify_pending (task_id, user_id, title, ts) "
                         "VALUES (?,?,?,?)", (task_id, user_id, str(title)[:120], _now()))
            conn.commit()
        finally:
            conn.close()
    except Exception:
        logger.exception("queue_done failed")


def unqueue(task_id):
    try:
        conn = _conn()
        try:
            conn.execute("DELETE FROM done_notify_pending WHERE task_id=?", (task_id,))
            conn.commit()
        finally:
            conn.close()
    except Exception:
        logger.exception("unqueue failed")


def sweep(gap_minutes=GAP_MINUTES):
    """Send one message per person whose latest tick is older than the gap."""
    sent = 0
    try:
        import wa_outbox
        conn = _conn()
        try:
            cutoff = datetime.now(timezone.utc).timestamp() - gap_minutes * 60
            rows = conn.execute("SELECT task_id, user_id, title, ts FROM done_notify_pending ORDER BY ts").fetchall()
            by_user = {}
            for tid, uid, title, ts in rows:
                by_user.setdefault(uid, []).append((tid, title, ts))
            emps = {e.get("id"): e for e in wa_outbox._employees()}
            for uid, items in by_user.items():
                last = max(datetime.strptime(i[2], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc).timestamp()
                           for i in items)
                if last > cutoff:
                    continue            # still ticking, wait for a quiet gap
                ids = [i[0] for i in items]
                conn.execute("DELETE FROM done_notify_pending WHERE task_id IN (%s)" % ",".join("?" * len(ids)), ids)
                conn.commit()
                name = (emps.get(uid) or {}).get("name") or uid
                if len(items) == 1:
                    text = f"*{name}* marked this task done:\n✅ {items[0][1]}"
                else:
                    text = (f"*{name}* marked {len(items)} tasks done:\n"
                            + "\n".join(f"✅ {i[1]}" for i in items[:15]))
                for rid in RECIPIENTS:
                    if rid == uid:
                        continue
                    jid = wa_outbox.wa_jid((emps.get(rid) or {}).get("whatsapp", ""))
                    if jid:
                        wa_outbox.enqueue(jid, text)
                        sent += 1
        finally:
            conn.close()
    except Exception:
        logger.exception("done_notify sweep failed")
    return sent
