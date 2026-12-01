# My Profile: design

Date: 2026-12-01. Status: approved by Abhinav on 2026-12-01.

## Intent

A "My Profile" page in Lumina for every active employee, following the supplied mockup (black, cream paper, orange and purple, serif headings, torn-paper and halftone collage). It is for fun, recognition and real rewards. Because rewards involve money and leave, points must be hard to fake.

## Goals

- Each person sees their own level, XP, stats, monthly progress, badges and rewards.
- Stats come from data Lumina already collects, with no extra daily work.
- XP counts only when a second person confirms the work.
- No reward happens without a founder's approval.

## Non-goals

- No payments, and no change to any leave balance.
- No team leaderboard.
- No change to how Daily Standup, attendance or the Project Board work.
- No XP for work done before launch, or from SOP Arcade.

## Anti-goals

It has failed if someone can raise their own XP alone, if it promises a reward the founders have not confirmed, or if it shows one employee another's private numbers.

## Approaches

| | How XP is earned | Trade-off |
|---|---|---|
| A. Automatic | Every ticked task, check-in and streak day | Quick, but easy to inflate |
| **B. Verified (chosen)** | Only work another person confirms; founders approve rewards | More to build; self-planners level up slowly |
| C. Founder-awarded | Monthly points from founders | Hard to game, but slow and can look like favouritism |

Abhinav picked B.

## Facts that shape it

- `delegated_from` on `standup_tasks` holds the assigner's **name**, not an id.
- The standup add, tick and delegate routes do not take identity from the login session.
- Searches of `local_store.py` found approval statuses but no saved approver.
- A pending standup task is copied to a new row each day.

So no existing record can prove XP. XP gets its own record, written only by a logged-in confirmation.

## XP rules

1. A task can earn XP when it is marked done, was assigned by another active employee, and is dated on or after launch.
2. It appears in the assigner's **To confirm** list. The assigner confirms or dismisses it. Vidit or Kshitij can do so as backup.
3. Nobody can confirm their own work. Self-added tasks earn nothing.
4. Each confirmed task gives 100 XP, once per task, however many daily copies exist.
5. At most 3 XP tasks per person per task day. Extra confirmations give 0.
6. Tasks can be confirmed for 14 days.
7. Awarded badges give 500 XP. Automatic badges give 0.
8. Vidit or Kshitij can void any XP entry, with a reason. Voided entries stay on record. Nobody can void or award for themselves.

Board approvals do not give XP in this version, because the approver is not recorded.

**Levels** (total XP): L1 0, L2 500, L3 1,500, L4 3,000, L5 5,000, L6 8,000, L7 12,000, L8 17,000. Everyone starts at L1. At the maximum of 300 XP a working day, L6 takes at least 27 working days of confirmed tasks (less with awarded badges); most people will take much longer. Names and thresholds live in `config/profile.json`.

## Stats

A "task" is counted once across its daily copies.

| Shown | Rule |
|---|---|
| Missions completed | All tasks marked done, all time |
| On-time delivery | Of done tasks with a due date, the share done on or before it. Shows a dash if there are none |
| Day streak | Consecutive working days with a check-in. Weekends, public holidays and approved leave neither add nor break it |
| Team rank | Place by XP this month, ties shared. Shows a dash at 0 XP |
| This month | Tasks done out of tasks listed this month. Pending with a blocker shows as "Pending", other open tasks as "In progress". Deleted and handed-over tasks are left out |

Stats may include self-added tasks, since they earn nothing. Check-ins are easier to fake than XP, so the streak earns nothing.

## Badges

| Badge | How it unlocks |
|---|---|
| The Finisher | Automatic: 100 tasks done |
| Speed Demon | Automatic: 5 tasks done before their due date |
| No Loose Ends | Automatic: 30 days with no overdue open task and at least 15 check-ins |
| Team Player | Awarded by Vidit or Kshitij, with a reason |
| The Clutch | Awarded by Vidit or Kshitij, with a reason |

Automatic badges use all existing history. Earned badges are never removed automatically.

## Rewards

| Level | Reward (proposed) |
|---|---|
| L6 | ₹1,500 bonus |
| L7 | 1 day extra leave |
| L8 | Gift of choice |

- Each reward shows "Proposed" until the founders confirm it in `config/profile.json`. A proposed reward cannot become Eligible.
- Reaching the level of a confirmed reward marks it **Eligible**. Vidit or Kshitij then approve or decline, never their own. Each is decided once per person.
- Approval only records the decision and notifies the person. Payment and leave are handled outside this page.
- The mockup also ties extra leave to a 30-day streak. This design ties rewards to levels only.

## Who sees what

| | Own | Colleague | Vidit, Kshitij |
|---|---|---|---|
| Photo, name, role, quote, level, badges | yes | yes | yes |
| XP, stats, monthly progress, rank, rewards | yes | no | yes |

Identity always comes from the login session. The server withholds private fields; hiding them in the page is not enough.

## Page

- `frontend/profile.html`. `?u=<id>` opens a colleague's public view.
- As in the mockup: hero, collage banner, stats strip, progress ring, badges, reward track.
- Sidebar links only to pages that exist (Dashboard, Daily Standup, Everyone's Tasks, Project Board, Calendar, SOP Arcade, My Profile).
- Search finds a teammate. The bell shows the number of items waiting for you and opens To confirm.
- Approvers also get a panel for reward decisions, badge awards and voiding.
- "Online" means seen in the last 5 minutes.
- You can change your own photo (JPG, PNG or WebP, 3 MB maximum) and quote (80 characters). Without a photo, initials show.
- Works at phone width. No emojis.
- A "How XP works" box states the rules above in plain words.
- Added to the dashboard navigation.

## Build

- Backend: `backend/routes/profile.py` and `backend/profile_store.py`.
- New tables: `profile_settings`, `xp_events` (unique per task), `xp_dismissals`, `badge_awards`, `reward_claims`.
- Tests on a temporary database must cover: self-confirmation refused, wrong confirmer refused, no double XP across daily copies, daily limit, private fields withheld, self-approval refused, proposed reward never Eligible.
- Release: What's new entry with how-to, and a note in `CLAUDE.md`.

## Art

Shared pieces made once in Google Flow: banner collage, sidebar mountain, 5 badge pieces and 3 reward pieces (10 images). No real people, logos or text in the images. Stored in `frontend/profile-art/`. Colleagues' photos are not uploaded to Flow. The page must look complete with CSS stand-ins if an image is missing or credits run out. Each download needs Abhinav's OK.

## Known limits

- Two people could confirm each other's easy tasks. The daily limit, visible XP log and voiding reduce this but do not stop it.
- Confirmation is only as safe as each login. Accounts with default or shared PINs, especially approvers', should get unique PINs before any reward is confirmed.

## Left to the builder

Exact layout, animation, level names, wording of empty states, and query structure.
