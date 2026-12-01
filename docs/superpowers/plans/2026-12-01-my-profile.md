# My Profile Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A "My Profile" page for every employee with stats, verified XP, levels, badges and founder-approved rewards.

**Architecture:** `profile_stats.py` reads existing standup and attendance data and writes nothing. `profile_store.py` owns the new XP, badge, reward and settings records. `routes/profile.py` is a thin session-authenticated layer, and a static page renders it.

**Tech Stack:** Flask blueprint, SQLite via `db.get_connection()`, Pillow (already in requirements), vanilla HTML/CSS/JS.

**Spec:** `docs/superpowers/specs/2026-12-01-my-profile-design.md`

## Global Constraints

- Identity comes only from `routes.leave._session_user_id()`; never from a body or query field.
- Approvers: `("emp001", "emp004")`. Nobody confirms, awards, voids or decides for themselves.
- Task XP 100; max 3 XP tasks per person per task day; confirm window 14 days; awarded badge 500; automatic badge 0.
- Level thresholds L1 to L8: 0, 500, 1500, 3000, 5000, 8000, 12000, 17000.
- Rewards: L6 "₹1,500 bonus", L7 "1 day extra leave", L8 "Gift of choice", all `"proposed"` at ship.
- Never change a leave balance. Never write to `standup_tasks`, `daily_attendance` or task tables.
- Active employee = status not in `{"inactive","disabled","left","removed","archived","former"}`, read live through `utils._load_employees()`.
- Dates are IST `YYYY-MM-DD`; pass `today` into logic so tests control it.
- New tables are created lazily by the profile modules, as `routes/sop.py` does.
- No emojis or AI wording in the UI.
- Tests are `scripts/test_profile_*.py`: temp DB (`db.DB_PATH = tmp; db.init_db()`), stubbed roster, plain asserts, run with `.venv/Scripts/python.exe`; each ends with `print("OK")`.
- Commit steps need Abhinav's OK, given when the execution method is chosen. Push (which deploys) only after a separate OK.

## Review Focus

1. A confirmed task is renamed, or carried to more days: no second XP. (Test in Task 2.)
2. A task is un-ticked before confirmation: confirm is refused. (Task 2.)
3. `delegated_from` is the owner, a former employee, unknown, or matches two active people: not confirmable. (Task 2.)
4. New joiner, first day of a month, Monday after a weekend, no check-in yet today: zeros or dashes, streak not broken, no error. (Task 1.)
5. Photo upload that is not an image, over 3 MB, or has huge pixel dimensions: refused with a message, old photo kept. (Task 4.)

---

### Task 1: Config and read-only stats

**Files:**
- Create: `config/profile.json`, `backend/profile_stats.py`
- Test: `scripts/test_profile_stats.py`

**Interfaces:**
- Produces:
  - `load_tasks(user_id: str) -> list[dict]` with `key, title, status, done_date, first_date, last_date, due_date, assigner_name, row_ids, rows`. `status` is `done|pending|blocked|deleted|delegated`; `rows` is `[(date, status, due_date)]`.
  - `stats(user_id: str, today: str) -> dict`: `{"missions": int, "on_time_pct": int|None, "streak": int, "month": {"done", "total", "in_progress", "pending", "pct"}}`.
  - `auto_badges(user_id: str, today: str) -> dict`: keys `finisher`, `speed_demon`, `no_loose_ends`, each `{"earned": bool, "current": int, "target": int}` (targets 100, 5, 30).
- `config/profile.json` keys: `launch_date` (string or null), `task_xp`, `daily_task_cap`, `confirm_days`, `badge_xp`, `levels` (`[{level, name, xp}]`), `rewards` (`[{level, title, status}]`), `badges` (`[{code, name, description, auto}]`, codes `finisher, speed_demon, team_player, no_loose_ends, the_clutch`).

**Rules the code must follow:**
- One task = same `notion_id` when set; otherwise same (lower-cased trimmed title, `carried_from or date`). `key` is a stable string of that.
- A task is `done` if any of its rows is done, with `done_date` the earliest such date. Otherwise its status is that of its latest row; a pending latest row with a blocker is `blocked`.
- `missions` counts done tasks. On-time: `done_date <= due_date`.
- Month counts cover tasks with a row in `today`'s month, excluding `deleted` and `delegated`; done means `done_date` in that month; `pending` counts `blocked`, `in_progress` the other open ones; `pct` is rounded, 0 when total is 0.
- Streak walks back from `today` over `daily_attendance` rows with a `checkin_time`. Skip weekends, office-calendar `holiday` days and approved full leave (`leave_store.on_leave_ids(date)`). A missing check-in today does not break it. A check-in on a skipped day does not add to it.
- Speed Demon counts `done_date < due_date`. No Loose Ends: `current` is the number of days, up to 30, ending today with no pending row whose `due_date` is before its row date; earned at 30 with at least 15 check-ins in those days.

- [ ] **Step 1: Write the failing test.** `scripts/test_profile_stats.py`, `today = "2026-12-14"` (a Monday). Seed for `emp003`:
  - task A: pending `12-09`, pending `12-10`, done `12-11` (both later rows `carried_from="2026-12-09"`), due `12-11`
  - task B: added and done `12-11`, no due date
  - task C: pending `12-11` with a blocker; task D: deleted; task E: delegated
  - check-ins `12-09`, `12-10`, `12-11`; none on the weekend or on `12-14`

```python
assert ps.stats("emp900", today) == {"missions": 0, "on_time_pct": None, "streak": 0,
    "month": {"done": 0, "total": 0, "in_progress": 0, "pending": 0, "pct": 0}}
s = ps.stats("emp003", today)
assert s["missions"] == 2 and s["on_time_pct"] == 100 and s["streak"] == 3
assert s["month"] == {"done": 2, "total": 3, "in_progress": 0, "pending": 1, "pct": 67}
assert len([t for t in ps.load_tasks("emp003") if t["status"] == "done"]) == 2
assert ps.stats("emp003", "2027-01-01")["month"]["pct"] == 0
assert ps.auto_badges("emp900", today)["finisher"] == {"earned": False, "current": 0, "target": 100}
```

  Add one case each: a holiday and an approved leave day inside the streak keep it unbroken; an ordinary missed weekday ends it.

- [ ] **Step 2:** Run `.venv/Scripts/python.exe scripts/test_profile_stats.py`. Expected: `ModuleNotFoundError: No module named 'profile_stats'`.
- [ ] **Step 3:** Write `config/profile.json` (values from Global Constraints, `launch_date: null`) and `backend/profile_stats.py` to the interfaces above.
- [ ] **Step 4:** Run the test. Expected: `OK`.
- [ ] **Step 5:** Commit "Profile: stats from standup and attendance data".

### Task 2: XP through confirmation

**Files:**
- Create: `backend/profile_store.py`
- Test: `scripts/test_profile_xp.py`

**Interfaces:**
- Consumes: `profile_stats.load_tasks`.
- Produces:
  - `class ProfileError(Exception)`: `ProfileError(message: str, status: int)`, with `.status`
  - `APPROVERS = ("emp001", "emp004")`
  - `load_config() -> dict`; `active_people() -> dict[str, dict]` (`id -> {name, role, whatsapp}`)
  - `confirm_queue(viewer_id: str, today: str) -> list[dict]` (`user_id, name, task_key, title, done_date, assigner_name`)
  - `confirm(viewer_id: str, owner_id: str, task_key: str, today: str) -> dict` returning `{"points": int}`
  - `dismiss(viewer_id: str, owner_id: str, task_key: str, today: str) -> None`
  - `total_xp(user_id: str) -> int`; `level_for(xp: int, cfg: dict) -> dict` (`level, name, xp, floor, next`)
- Tables: `xp_events(id, user_id, source TEXT, source_key TEXT, row_ids TEXT, title, points, task_date, confirmed_by, awarded_on, voided_by, voided_reason, voided_at, UNIQUE(user_id, source_key))`; `xp_dismissals(user_id, source_key, row_ids, dismissed_by, dismissed_on, UNIQUE(user_id, source_key))`.

**Rules:**
- Eligible: status `done`, `done_date >= launch_date` (null launch date means nothing is eligible), age at most `confirm_days`, and `assigner_name` matches the name of exactly one active employee (case-insensitive, whole name) who is not the owner.
- Confirmer: that assigner, or an approver; never the owner (403).
- Refuse with 409 when the task is not eligible, or when its `source_key` or any of its row ids is already in `xp_events` or `xp_dismissals`. Use `BEGIN IMMEDIATE` so two simultaneous taps cannot both pass the check or the cap.
- The event is stored with 0 points when the owner already has `daily_task_cap` non-voided, non-zero task events for that `done_date`.

- [ ] **Step 1: Write the failing test.** Roster: emp001, emp002, emp003, emp004, plus a `left` emp010 and two active people both named "Sam". Launch `2026-12-01`, today `2026-12-10`. Assert:
  - owner confirming own task raises `ProfileError` 403; a third employee raises 403; the assigner gets `{"points": 100}`; an approver can confirm another assigned task.
  - confirming again raises 409; after inserting a carried copy of the row, and again after renaming the row's title, it still raises 409 and `total_xp` is unchanged.
  - a task set back to `pending` before confirm raises 409.
  - `delegated_from` equal to the owner's name, the left person, "Nobody", "Sam", or empty never appears in `confirm_queue` and raises 409.
  - done before launch, done 15 days ago, and `launch_date=None` are not eligible.
  - four tasks on one day give points `[100, 100, 100, 0]`.
  - a dismissed task leaves the queue and cannot be confirmed.
  - `level_for(0, cfg)["level"] == 1`, `level_for(499, cfg)["level"] == 1`, `level_for(500, cfg)["level"] == 2`, `level_for(99999, cfg)["next"] is None`.
- [ ] **Step 2:** Run it. Expected: `ModuleNotFoundError: No module named 'profile_store'`.
- [ ] **Step 3:** Implement the interfaces above.
- [ ] **Step 4:** Run. Expected: `OK`.
- [ ] **Step 5:** Commit "Profile: XP only through second-person confirmation".

### Task 3: Badges, voiding, rank, rewards

**Files:**
- Modify: `backend/profile_store.py`
- Test: `scripts/test_profile_rewards.py`

**Interfaces:**
- Consumes: Task 1 `auto_badges`, Task 2 functions.
- Produces:
  - `badges(user_id, today) -> list[dict]` (`code, name, description, auto, earned, current, target, earned_on, reason`)
  - `award_badge(approver_id, user_id, code, reason, today) -> None`
  - `void_xp(approver_id, event_id: int, reason: str) -> None`
  - `xp_log(user_id) -> list[dict]` (`id, source, title, points, awarded_on, confirmed_by, voided_reason`)
  - `month_rank(user_id, today) -> int | None`
  - `rewards(user_id, cfg) -> list[dict]` (`level, title, status, state`) with `state` in `proposed|locked|eligible|approved|declined`
  - `decide_reward(approver_id, user_id, level: int, approve: bool, today) -> None`
- Tables: `badge_awards(user_id, code, awarded_by, reason, awarded_on, UNIQUE(user_id, code))` (automatic unlocks are saved here with `awarded_by='auto'` the first time `badges` sees them, so they are never removed); `reward_claims(user_id, level, title, decision, decided_by, decided_on, UNIQUE(user_id, level))`.

**Rules:**
- Award: approver only, not self, only non-auto codes, reason required; adds a `badge` XP event of 500 outside the daily cap.
- Void: approver only, not own entry, reason required, row stays. A voided badge event leaves the badge itself.
- Rank: sum of non-voided points with `awarded_on` in the month, among active people; ties share a place and the next place skips; 0 XP gives `None`.
- `decide_reward` needs an approver who is not the owner (403) and state `eligible` (else 409). Approve and decline each send one WhatsApp through `wa_outbox.enqueue(wa_outbox.wa_jid(number), text)`. A failed send does not undo the decision.

- [ ] **Step 1: Write the failing test.** Assert: non-approver award, self-award, awarding `finisher`, and empty reason each raise; a good award adds exactly 500 and a repeat raises 409; an earned auto badge stays earned after its source rows are deleted; self-void raises 403; voiding lowers `total_xp` and the same task still cannot be re-confirmed; two people tied at the top both rank 1 and the next is 3; a proposed reward stays `proposed` at 99999 XP and deciding it raises 409; with L6 set to `confirmed` and 8000 XP the state is `eligible`; self-decision raises 403; after approval the state is `approved`, a second decision raises 409, and exactly one outbox message exists; `comp_off_ledger` and `employee_leave` row counts are unchanged.
- [ ] **Step 2:** Run it. Expected: `AttributeError` naming the first missing function.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run all three profile tests. Expected: `OK` each.
- [ ] **Step 5:** Commit "Profile: badges, voiding, rank and founder-approved rewards".

### Task 4: Routes, quote and photo

**Files:**
- Create: `backend/routes/profile.py`
- Modify: `backend/app.py:145-146` (register `profile_bp` after `sop_bp`), `backend/profile_store.py`
- Test: `scripts/test_profile_routes.py`

**Interfaces:**
- Consumes: everything above.
- Produces in `profile_store`: `get_settings(user_id) -> {"quote": str, "photo": str}`, `set_quote(user_id, text) -> str`, `save_photo(user_id, raw: bytes, upload_dir: Path) -> str`; table `profile_settings(user_id PRIMARY KEY, quote, photo)`.
- Produces routes (all 401 without a session):

| Route | Result |
|---|---|
| `GET /api/profile?u=` | public fields: `user_id, name, role, quote, photo, online, level: {level, name}, badges (earned only), view: "public"`. Owner or approver also get `view: "own"` or `"approver"`, full `level`, `stats`, `rank`, `badges` (all), `rewards`, `xp_log`. No `u` means self. Unknown or inactive `u` is 404 |
| `GET /api/profile/people` | `{"people": [{user_id, name, role, photo}]}` |
| `GET /api/profile/confirmations` | `{"items": confirm_queue(...)}` |
| `POST /api/profile/confirm` | body `{user_id, task_key, action: "confirm" or "dismiss"}`; `user_id` is the task owner |
| `POST /api/profile/quote` | body `{quote}` |
| `POST /api/profile/photo` | multipart field `photo` |
| `GET /api/profile/admin` | approvers: `{"eligible": [{user_id, name, level, title}]}` excluding self |
| `POST /api/profile/badges` | body `{user_id, code, reason}` |
| `POST /api/profile/xp/<int:event_id>/void` | body `{reason}` |
| `POST /api/profile/rewards/decide` | body `{user_id, level, approve}` |

**Rules:**
- `ProfileError` becomes its status with `{"error": msg}`.
- Public `badges` entries carry only `code, name, description, earned_on`.
- `photo` is a URL: the uploaded `/uploads/profile/...`, else `avatars/<id>.jpg` if that file exists, else `""`.
- `online`: today's `last_seen_at` is within 5 minutes.
- Quote: whitespace collapsed, cut to 80 characters.
- Photo: reject over 3 MB before decoding (413); accept only what Pillow identifies as JPEG, PNG or WEBP (400); reject more than 25 million pixels; apply EXIF orientation, convert to RGB, shrink to fit 800x800, save as JPEG (which drops metadata) under `upload_dir/profile/<uid>_<random hex>.jpg`; delete the previous uploaded file only after the new one is saved. The route's `UPLOAD_DIR` is `logs/uploads`, a module variable the test overrides.

- [ ] **Step 1: Write the failing test** with `routes.profile._uid` stubbed as in `scripts/test_leave_routes.py`. Assert: every route 401 with no session; a colleague's response has no `stats`, `rank`, `rewards`, `xp_log` and `set(level) == {"level", "name"}`; owner and approver responses have them; `?u=emp010` (left) is 404; the owner posting `confirm` for their own task gets 403 whatever else the body says; a non-approver gets 403 on `admin`, badges, void and decide; a 200-character quote is stored as 80; a text file, a 4 MB payload and a 6000x6000 PNG are refused and the earlier `photo` is unchanged; a valid 2000 px PNG is stored as JPEG no larger than 800 px.
- [ ] **Step 2:** Run it. Expected: `ModuleNotFoundError: No module named 'routes.profile'`.
- [ ] **Step 3:** Implement and register the blueprint.
- [ ] **Step 4:** Run all profile tests, then from `backend/`: `../.venv/Scripts/python.exe -c "import app"`. Expected: `OK` each; import succeeds (a local `no such table: tasks` log line is expected).
- [ ] **Step 5:** Commit "Profile: API".

### Task 5: The page

**Files:**
- Create: `frontend/profile.html`, `frontend/profile.css`, `frontend/profile.js`
- Test: a scratchpad harness (stubbed `fetch`, no `auth.js`) plus headless Chrome screenshots

**Interfaces:**
- Consumes: the Task 4 routes. Art paths: `profile-art/banner.jpg, mountain.png, badge-<code>.png, reward-6.png, reward-7.png, reward-8.png`.

**Rules:**
- Layout, colours and section order follow the supplied mockup and the spec's Page section. Load `auth.js`, then `profile.js`.
- Every user-entered string (quote, title, reason, name) is set with `textContent`.
- Every art slot has a CSS background underneath, so a missing file leaves a finished-looking block with no broken-image icon.
- Public view renders only hero and badges. To confirm, approver panel and "How XP works" follow the spec. Reasons are typed in an in-page field, with no native dialogs.
- A failed request shows the server's `error` text and changes nothing on screen.

- [ ] **Step 1:** Build the three files.
- [ ] **Step 2:** Run `node --check frontend/profile.js`. Expected: no output.
- [ ] **Step 3:** Screenshot with the harness: own view with data, empty new joiner, public view, approver view, at 1600 px and at 390 px (inside a 390 px iframe). Expected: no sideways scroll, no broken images, no `undefined` or `NaN` on screen.
- [ ] **Step 4:** Feed a quote of `<img src=x onerror=alert(1)>` through the harness. Expected: shown as text.
- [ ] **Step 5:** Commit "Profile: page".

### Task 6: Art from Google Flow

**Files:**
- Create: `frontend/profile-art/` (the 10 files named in Task 5)

**Rules:**
- Ask Abhinav which connected Chrome to use before any browser action. Work in a new tab.
- Show the 10 prompts and the credit cost visible in Flow before generating. One generation per image; ask before any retry.
- Shared style in every prompt: vintage halftone cut-paper collage, black, cream, burnt orange and muted purple; no people's faces, no logos, no text.
- Before each download, state file name, source and size, and wait for a yes. A yes to a list naming all files counts.
- If credits run out or Flow fails twice, stop; the CSS stand-ins ship.

- [ ] **Step 1:** Generate, get download approval, save under the exact names, shrink each to at most 250 KB with Pillow.
- [ ] **Step 2:** Re-run the Task 5 screenshots. Expected: art sits in its slots without hiding text.
- [ ] **Step 3:** Commit "Profile: collage art".

### Task 7: Navigation, release, notes

**Files:**
- Modify: `frontend/dashboard.html:352` (add "My Profile" beside SOP Arcade), `config/profile.json`, `config/releases.json`, `CLAUDE.md`

- [ ] **Step 1:** Add the nav link.
- [ ] **Step 2:** Set `launch_date` to the day of the push.
- [ ] **Step 3:** Run `python scripts/add_release.py "Your profile page" "See your level, missions, streak and badges" "Finished a task someone assigned you? They confirm it and you get XP" "Rewards show as proposed until the founders confirm them" --how "Open the Dashboard, then My Profile. Check To confirm for work others finished for you."`
- [ ] **Step 4:** Add the next numbered `CLAUDE.md` gotcha: files, XP rules, who sees what, rewards stay `proposed` until `config/profile.json` changes.
- [ ] **Step 5:** Run all profile tests and `import app`. Expected: pass.
- [ ] **Step 6:** Commit. Ask Abhinav before pushing; remind them that unique PINs are needed before any reward is marked confirmed. After deploy, check that `GET /api/profile` without a login returns 401, and tell Abhinav what was announced.
