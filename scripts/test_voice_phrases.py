"""How people actually say things: every phrase is run through the same routing the
WhatsApp bot and Alexa use (no model), and the tools behind the fast routes are
executed against a scratch database. `expect` is the tool the phrase must reach
directly, or None when it is meant for the model.

    python scripts/test_voice_phrases.py
"""
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "backend"))

import db  # noqa: E402

db.DB_PATH = os.path.join(tempfile.gettempdir(), "voicephrases.db")
if os.path.exists(db.DB_PATH):
    os.remove(db.DB_PATH)
db.init_db()

import whatsapp_agent as w  # noqa: E402
from utils import today_ist  # noqa: E402

CASES = [
    # --- my tasks
    ("what are my tasks", "get_my_tasks"), ("what is on my standup", "get_my_tasks"),
    ("what's pending", "get_my_tasks"), ("show me my tasks", "get_my_tasks"),
    ("my tasks", "get_my_tasks"), ("can you please show me my tasks", "get_my_tasks"),
    ("hey tell me what are my tasks", "get_my_tasks"), ("what do i have today", "get_my_dashboard"),
    ("what's my day", "get_my_dashboard"), ("my dashboard", "get_my_dashboard"),
    ("give me my dashboard", "get_my_dashboard"), ("could you give me my dashboard please", "get_my_dashboard"),
    # --- mark done / add
    ("mark the reel as done", "update_standup_task"), ("mark reel done", "update_standup_task"),
    ("i finished the poster", "update_standup_task"), ("done with the poster", "update_standup_task"),
    ("please mark the logo as done", "update_standup_task"),
    ("add shoot edit to my standup", "add_standup_task"), ("put shoot edit on my standup", "add_standup_task"),
    ("please add buy milk to my daily standup", "add_standup_task"),
    # --- attendance
    ("who has logged in today", "get_attendance"), ("who hasn't logged in", "get_attendance"),
    ("who is in the office", "get_attendance"), ("who is absent today", "get_attendance"),
    ("can you tell me who has logged in today", "get_attendance"),
    ("did nupur come in today", "get_attendance"), ("is nupur in", "get_attendance"),
    ("has nupur logged in", "get_attendance"), ("what time did nupur log in", "get_attendance"),
    ("when did happy leave yesterday", "get_attendance"), ("who was first to log in", "get_attendance"),
    ("what time did everyone log in", "get_attendance"),
    ("who is on leave", "get_attendance"), ("who is on leave today", "get_attendance"),
    ("who is off today", "get_attendance"), ("who's absent", "get_attendance"),
    # --- a teammate's tasks
    ("nupur's tasks", "get_teammate_tasks"), ("what are nupur's tasks", "get_teammate_tasks"),
    ("what is nupur working on", "get_teammate_tasks"), ("give me nupur's tasks", "get_teammate_tasks"),
    ("what is happy doing today", "get_teammate_tasks"), ("what has lakshmi finished", "get_teammate_tasks"),
    ("show me nupur's standup", "get_teammate_tasks"), ("what is the team doing today", "get_team_standup"),
    ("who is working on what", "get_team_standup"), ("what is everyone working on", "get_team_standup"),
    # --- management / board
    ("what is at risk", "get_management_view"), ("who is overloaded", "get_management_view"),
    ("who is waiting on me", "get_management_view"), ("what did we complete this week", "get_management_view"),
    ("what needs vg", "get_management_view"),
    ("what's blocked", "get_management_view"), ("what is blocked", "get_management_view"),
    ("show me all blocked projects", "get_management_view"), ("any blockers", "get_management_view"),
    ("what is stuck", "get_management_view"),
    ("what needs approval", "get_pending_approvals"), ("what's pending approval", "get_pending_approvals"),
    ("any approvals pending", "get_pending_approvals"), ("what is waiting for approval", "get_pending_approvals"),
    ("show me pending approvals", "get_pending_approvals"),
    ("what's overdue", "get_task_schedule"), ("what is overdue", "get_task_schedule"),
    ("any overdue tasks", "get_task_schedule"), ("show me overdue tasks", "get_task_schedule"),
    ("what's due this week", "get_task_schedule"),
    ("what's going live tomorrow", "get_content_calendar"), ("what is going live today", "get_content_calendar"),
    ("what are we posting this week", "get_content_calendar"), ("show me the content calendar", "get_content_calendar"),
    ("what's going out tomorrow", "get_content_calendar"), ("what is posting next week", "get_content_calendar"),
    # --- leave
    ("any pending leave requests", "get_pending_leave"), ("any leave requests", "get_pending_leave"),
    ("who applied for leave", "get_pending_leave"), ("how many leave days do i have", "get_leave_balance"),
    ("what is my leave balance", "get_leave_balance"), ("how much leave do i have left", "get_leave_balance"),
    # --- must go to the model (writes / free-form), never misrouted to a read
    ("remind me to call nupur at 4 pm", None), ("remind vidit at 3 pm about the meeting", None),
    ("tell kshitij the files are ready", None), ("message nupur that the shoot is moved", None),
    ("post in the team group that lunch is at 2", None), ("approve the omotec reel", None),
    ("reject the mellow post", None), ("approve lakshmi's leave", None),
    ("assign the omotec reel to lakshmi for tomorrow", None), ("move nupur's poster to friday", None),
    ("delay the poster to monday", None), ("check in nupur", None), ("check me out", None),
    ("write a caption for the diwali post", None), ("draft an email to the client", None),
    ("should we take the new project", None), ("explain what a content calendar is", None),
    ("mark nupur on leave tomorrow", None), ("add a task for nupur", None),
]


def main() -> int:
    bad = 0
    for phrase, expect in CASES:
        got = w._fast_standup_command(phrase)
        tool = got[0] if got else None
        ok = (tool == expect)
        if not ok:
            bad += 1
        print(f"{'ok ' if ok else 'BAD'} {phrase:55} -> {tool}" + ("" if ok else f"   (wanted {expect})"))
    # run every distinct fast tool for real against the scratch DB, as a person and as the office profile
    d = today_ist()
    c = db.get_connection()
    c.execute("insert into standup_tasks (user_id,date,title,status) values ('emp002',?,'Reel edit','pending')", (d,))
    c.execute("insert into daily_attendance (user_id,date,checkin_time) values ('emp002',?,'10:40:00')", (d,))
    c.commit()
    c.close()
    people = {"person": {"kind": "employee", "id": "emp002", "name": "Nupur", "role": ""},
              "office": {"kind": "employee", "id": "office", "name": "Human", "role": "Office admin"}}
    ran = {}
    for phrase, expect in CASES:
        got = w._fast_standup_command(phrase)
        if got and got[0] not in ran:
            ran[got[0]] = got[1]
    for tool, args in ran.items():
        for who, ident in people.items():
            try:
                out = w._run_tool(tool, args, ident, in_group=False, turn={"sticker": None})
                ok = isinstance(out, str) and out.strip() != ""
            except Exception as e:  # a tool crashing is a real failure
                out, ok = f"EXC {e}", False
            if not ok:
                bad += 1
            print(f"{'ok ' if ok else 'BAD'} tool {tool:24} as {who:7} -> {str(out)[:70]!r}")
    print("\nfailures:", bad)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
