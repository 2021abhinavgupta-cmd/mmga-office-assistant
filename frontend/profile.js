// My Profile. All names, titles, quotes and reasons are set with textContent.
(function () {
  "use strict";

  const API = location.hostname === "localhost" ? "http://localhost:5000" : location.origin;
  const target = new URLSearchParams(location.search).get("u") || "";
  const $ = (id) => document.getElementById(id);
  let profile = null;
  let people = [];

  function el(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined && text !== null) node.textContent = text;
    return node;
  }

  function say(text) {
    $("message").textContent = text || "";
    $("message").hidden = !text;
    if (text) $("message").scrollIntoView({ block: "nearest" });
  }

  async function api(path, options) {
    const res = await fetch(API + path, Object.assign({ credentials: "include" }, options));
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.error || "Something went wrong. Please try again.");
    return data;
  }

  const send = (path, body) => api(path, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  });

  // Runs a change, then reloads. On failure shows the server's message and leaves the page as it was.
  async function act(button, work) {
    button.disabled = true;
    say("");
    try {
      await work();
      await load();
    } catch (e) {
      say(e.message);
    } finally {
      button.disabled = false;
    }
  }

  // A second tap is needed for choices that cannot be undone.
  function twoTap(button, run) {
    const label = button.textContent;
    let timer = null;
    button.addEventListener("click", () => {
      if (!timer) {
        button.textContent = "Tap again to " + label.toLowerCase();
        timer = setTimeout(() => { button.textContent = label; timer = null; }, 4000);
        return;
      }
      clearTimeout(timer);
      timer = null;
      button.textContent = label;
      run(button);
    });
  }

  // The drawn stand-in stays unless the picture really loads.
  function art(node, file) {
    const img = new Image();
    img.className = "art-img";
    img.alt = "";
    img.onload = () => node.prepend(img);
    img.src = "profile-art/" + file;
    return node;
  }

  const REDUCED = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches;
  const STREAK_GOALS = [3, 7, 14, 30, 60, 100];
  let firstLoad = true;

  // Counts a number up (or down) so a change is seen, not just shown.
  function countUp(node, from, to, format) {
    if (REDUCED || from === to) { node.textContent = format(to); return; }
    const start = performance.now(), span = 900;
    const tick = (now) => {
      const t = Math.min(1, (now - start) / span);
      node.textContent = format(Math.round(from + (to - from) * (1 - Math.pow(1 - t, 3))));
      if (t < 1) requestAnimationFrame(tick);
    };
    requestAnimationFrame(tick);
  }

  const todayIST = () => new Date().toLocaleDateString("en-CA", { timeZone: "Asia/Kolkata" });

  function confetti(count) {
    if (REDUCED) return;
    const colors = ["#ee6a1f", "#ffb27a", "#ece2cf", "#d9a441", "#8a63c9", "#3fd06b"];
    for (let i = 0; i < count; i++) {
      const bit = el("span", "confetti");
      bit.style.left = Math.random() * 100 + "vw";
      bit.style.background = colors[i % colors.length];
      bit.style.setProperty("--x", (Math.random() * 240 - 120) + "px");
      bit.style.setProperty("--r", (Math.random() * 900 - 450) + "deg");
      bit.style.setProperty("--t", (2.4 + Math.random() * 1.8) + "s");
      bit.style.setProperty("--d", Math.random() * .7 + "s");
      document.body.append(bit);
      setTimeout(() => bit.remove(), 5200);
    }
  }

  function toast(text) {
    const t = el("div", "pop-toast", text);
    t.setAttribute("role", "status");
    document.body.append(t);
    setTimeout(() => t.remove(), 4300);
  }

  function levelUp(p, lines) {
    const veil = el("div", "cele");
    const card = el("div", "cele-card");
    const close = el("button", null, "Keep going");
    card.append(el("small", null, "LEVEL UP"), el("h2", null, "LVL " + p.level.level),
      el("div", "lv", p.level.name));
    lines.forEach((t) => card.append(el("p", null, t)));
    card.append(close);
    veil.append(card);
    const done = () => { veil.remove(); document.removeEventListener("keydown", esc); };
    const esc = (ev) => { if (ev.key === "Escape") done(); };
    veil.addEventListener("click", done);
    document.addEventListener("keydown", esc);
    document.body.append(veil);
    close.focus();
    confetti(70);
  }

  // What changed since this person last opened the page. Only on their own profile.
  function readSeen(p) {
    if (p.view !== "own") return { before: null, now: null };
    const key = "lumina_profile_seen_" + p.user_id;
    let before = null;
    try { before = JSON.parse(localStorage.getItem(key)); } catch (e) { before = null; }
    if (before && typeof before.xp !== "number") before = null;
    const now = { xp: p.level.xp, level: p.level.level,
      badges: p.badges.filter((b) => b.earned).map((b) => b.code) };
    try { localStorage.setItem(key, JSON.stringify(now)); } catch (e) { /* none */ }
    return { before, now };
  }

  function celebrate(p, seen) {
    if (p.view !== "own") return;
    const demo = new URLSearchParams(location.search).get("celebrate") === "1";
    if (!seen.before && !demo) return;
    const b = seen.before || { xp: 0, level: 0, badges: [] };
    const gained = demo ? 0 : seen.now.xp - b.xp;
    const fresh = demo ? [] : p.badges.filter((x) => x.earned && !(b.badges || []).includes(x.code));
    if (demo || seen.now.level > b.level) {
      const lines = [];
      if (gained > 0) lines.push("+" + num(gained) + " XP since your last visit");
      fresh.forEach((x) => lines.push("Badge unlocked: " + x.name));
      const prize = p.rewards.find((r) => r.level === p.level.level);
      if (prize) lines.push("Reward at this level: " + prize.title + ". Founders still decide, it is not promised.");
      setTimeout(() => levelUp(p, lines), 500);
    } else if (gained > 0 || fresh.length) {
      const parts = [];
      if (gained > 0) parts.push("+" + num(gained) + " XP");
      fresh.forEach((x) => parts.push("Badge unlocked: " + x.name));
      setTimeout(() => { toast(parts.join("   "));
        if (gained > 0) confetti(24); }, 600);
    }
  }

  const initials = (name) => name.split(/\s+/).map((w) => w[0] || "").join("").slice(0, 2).toUpperCase();
  const num = (n) => Number(n).toLocaleString("en-IN");

  function renderHero(p, before) {
    const own = p.view === "own";
    document.title = (own ? "My Profile" : p.name) + " | Lumina";
    $("page-title").textContent = own ? "My Profile" : p.name;
    $("name").textContent = p.name;
    $("role").textContent = [p.role, initials(p.name)].filter(Boolean).join("  \u00b7  ");
    $("online").hidden = !p.online;
    $("quote").textContent = p.quote ? "“" + p.quote + "”" : "";
    $("quote-edit").hidden = !own;
    $("quote-edit").textContent = p.quote ? "Edit your line" : "Add your line";
    $("photo-edit").hidden = !own;

    $("initials").textContent = initials(p.name);
    const photo = $("photo");
    photo.hidden = true;
    $("initials").hidden = false;
    if (p.photo) {
      photo.onload = () => { photo.hidden = false; $("initials").hidden = true; };
      photo.src = p.photo;
    }

    $("level-number").textContent = "LVL " + p.level.level;
    $("level-name").textContent = p.level.name;
    $("xp").hidden = p.view === "public";
    if (p.view !== "public") {
      const lv = p.level;
      const shareOf = (xp) => lv.next === null ? 1
        : Math.max(0, Math.min(1, (xp - lv.floor) / (lv.next - lv.floor)));
      const moved = before && before.xp !== lv.xp;
      const startShare = !moved ? shareOf(lv.xp) : before.level === lv.level ? shareOf(before.xp) : 0;
      const fill = $("xp-fill");
      fill.style.transition = "none";
      fill.style.width = startShare * 100 + "%";
      void fill.offsetWidth;
      fill.style.transition = "";
      requestAnimationFrame(() => { fill.style.width = shareOf(lv.xp) * 100 + "%"; });
      const label = (v) => lv.next === null ? num(v) + " XP, top level" : num(v) + " / " + num(lv.next) + " XP";
      countUp($("xp-text"), moved ? before.xp : lv.xp, lv.xp, label);
      let more = $("xp-more");
      if (!more) { more = el("p", "xp-more"); more.id = "xp-more"; $("xp").append(more); }
      const upcoming = p.levels.find((l) => l.level === lv.level + 1);
      more.textContent = upcoming ? num(lv.next - lv.xp) + " XP to reach " + upcoming.name : "You reached the top level";
    }
  }

  function icon(name) {
    const ns = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(ns, "svg");
    const use = document.createElementNS(ns, "use");
    use.setAttribute("href", "#i-" + name);
    svg.append(use);
    return svg;
  }

  function renderStats(s, rank) {
    const cells = [
      ["target", num(s.missions), "Missions Completed"],
      ["bolt", s.on_time_pct === null ? "-" : s.on_time_pct + "%", "On-Time Delivery"],
      ["flame", num(s.streak), "Day Streak"],
      ["people", rank ? "#" + rank : "-", "Team Rank (This Month)"],
    ];
    const goal = STREAK_GOALS.find((g) => g > s.streak);
    const helps = [
      "Missions Completed: every task you ticked done in Daily Standup, all time. A confirmed one also earns XP.",
      "On-Time Delivery: of your finished tasks that had a due date, the share you finished on or before it.",
      "Day Streak: working days in a row that you checked in. Weekends, holidays and approved leave do not break it. "
        + (goal ? "Next goal: " + goal + " days." : "You passed every streak goal."),
      "Team Rank: your place among the team this month, ordered by XP earned this month. It shows a dash until you earn your first XP of the month.",
    ];
    $("stat-help").hidden = true;
    $("stats").replaceChildren(...cells.map(([name, value, label], i) => {
      const box = el("div", "stat");
      box.tabIndex = 0;
      box.setAttribute("role", "button");
      box.title = "Tap to learn what this means";
      const words = el("div");
      const big = el("b", null, value);
      if (firstLoad && (i === 0 || i === 2)) countUp(big, 0, Number(String(value).replace(/,/g, "")) || 0, num);
      words.append(big, el("span", null, label));
      box.append(icon(name), words);
      const toggle = () => {
        const same = box.classList.contains("on");
        document.querySelectorAll(".stat.on").forEach((n) => n.classList.remove("on"));
        $("stat-help").hidden = same;
        if (!same) { box.classList.add("on"); $("stat-help").textContent = helps[i]; }
      };
      box.addEventListener("click", toggle);
      box.addEventListener("keydown", (ev) => {
        if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); toggle(); }
      });
      return box;
    }));

    const m = s.month;
    $("ring").style.background = "conic-gradient(var(--orange) " + m.pct + "%, #cdbfa4 0)";
    $("ring-pct").textContent = m.pct + "%";
    $("ring-text").textContent = m.done + " / " + m.total + " Missions";
    $("ring-legend").replaceChildren(...[
      ["Completed", m.done, "done"], ["In Progress", m.in_progress, ""], ["Pending", m.pending, ""],
    ].map(([label, value, cls]) => {
      const li = el("li", cls);
      li.append(el("span", null, label), el("b", null, value));
      return li;
    }));
  }

  const badgeStatus = (b, earned) =>
    earned ? "Earned" : b.auto ? b.current + " of " + b.target : "Awarded by founders";

  function renderBadges(p) {
    const list = p.badges.map((b) => {
      const earned = p.view === "public" || b.earned;
      const card = el("div", "badge" + (earned ? "" : " locked"));
      card.tabIndex = 0;
      card.setAttribute("role", "button");
      const picture = art(el("div", "art"), "badge-" + b.code + ".png");
      if (!earned) picture.append(el("em", null, badgeStatus(b, earned)));
      card.title = "Tap for details";
      card.append(picture, el("strong", null, b.name), el("p", null, b.description));
      if (p.view !== "public") {
        if (!earned && b.auto && b.target) {
          const track = el("div", "badge-track");
          const fill = el("i");
          fill.style.width = Math.round(100 * b.current / b.target) + "%";
          track.append(fill);
          card.append(track);
        }
        card.append(el("span", "badge-state", earned ? "Unlocked" : b.auto ? b.current + " of " + b.target : "From founders"));
      }
      const open = () => showBadge(p, b, earned);
      card.addEventListener("click", open);
      card.addEventListener("keydown", (ev) => {
        if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); open(); }
      });
      return card;
    });
    $("badges").replaceChildren(...(list.length ? list : [el("p", "small", "No badges yet.")]));
  }

  function showBadge(p, b, earned) {
    $("detail-title").textContent = b.name;
    const lines = [b.description + "."];
    if (earned && b.earned_on) lines.push("Earned on " + b.earned_on + ".");
    if (b.reason) lines.push("Reason: " + b.reason + ".");
    if (!earned && !b.auto) lines.push("Founders award this one when they see it. It gives " + ((p.rules && p.rules.badge_xp) || 500) + " XP.");
    if (!earned && b.auto) lines.push("It unlocks by itself. Keep going, the bar below shows how close you are.");
    $("detail-text").textContent = lines.join(" ");
    const track = !earned && b.auto && b.target;
    $("detail-bar").hidden = !track;
    $("detail-count").textContent = track ? b.current + " of " + b.target : earned ? "Unlocked" : "";
    if (track) $("detail-fill").style.width = Math.round(100 * b.current / b.target) + "%";
    $("detail").showModal();
  }

  // Quests are goals read from numbers the page already has. They never create XP.
  function buildQuests(p) {
    const s = p.stats, lv = p.level, r = p.rules, quests = [];
    const today = todayIST();
    const got = p.xp_log.filter((e) => !e.voided_reason && String(e.awarded_on).slice(0, 10) === today)
      .reduce((a, e) => a + (e.points || 0), 0);
    const cap = r.task_xp * r.daily_task_cap;
    quests.push({ icon: "bolt", title: "Daily XP", cur: Math.min(got, cap), max: cap, unit: "XP",
      line: got >= cap ? "Daily limit reached. Back tomorrow." : "Confirmed tasks today",
      chip: "+" + r.task_xp + " each", done: got >= cap,
      how: "Finish a task a teammate assigned you and ask them to tap Confirm. Each confirmed task gives " +
        r.task_xp + " XP, up to " + r.daily_task_cap + " a day." });

    const upcoming = p.levels.find((l) => l.level === lv.level + 1);
    if (upcoming) {
      const need = lv.next - lv.xp;
      quests.push({ icon: "star", title: "Reach " + upcoming.name, cur: lv.xp - lv.floor, max: lv.next - lv.floor, unit: "XP",
        line: num(need) + " XP to go", chip: "Level " + upcoming.level, done: false,
        how: "About " + Math.ceil(need / r.task_xp) + " more confirmed task" + (Math.ceil(need / r.task_xp) === 1 ? "" : "s") +
          " (" + r.task_xp + " XP each). Founder badges give " + r.badge_xp + " XP." });
    } else {
      quests.push({ icon: "star", title: "Top level", cur: 1, max: 1, unit: "", line: "You are a Legend", chip: "Done", done: true,
        how: "There is no higher level. Keep your streak and badges going." });
    }

    const goal = STREAK_GOALS.find((g) => g > s.streak);
    quests.push({ icon: "flame", title: "Keep the streak", cur: s.streak, max: goal || s.streak || 1, unit: "days",
      line: goal ? (goal - s.streak) + " more day" + (goal - s.streak === 1 ? "" : "s") + " to " + goal : "Every goal passed",
      chip: "Streak", done: !goal,
      how: "Check in on every working day. Weekends, holidays and approved leave do not break it." });

    const open = p.badges.filter((b) => b.auto && !b.earned && b.target);
    open.sort((a, b) => b.current / b.target - a.current / a.target);
    if (open.length) {
      const b = open[0];
      quests.push({ icon: "check", title: b.name, cur: b.current, max: b.target, unit: "",
        line: b.description, chip: "Badge", done: false,
        how: "Closest badge to unlock: " + b.current + " of " + b.target + ". It unlocks by itself, no one has to approve it." });
    } else {
      const m = s.month;
      quests.push({ icon: "target", title: "Month goal", cur: m.done, max: m.total || 1, unit: "",
        line: m.total ? (m.total - m.done) + " more mission" + (m.total - m.done === 1 ? "" : "s") + " this month" : "No missions yet",
        chip: "Month", done: m.total > 0 && m.done >= m.total,
        how: "Missions are the tasks on your daily standup this month. Tick them done as you finish." });
    }
    return quests;
  }

  function renderQuests(p) {
    $("quest-list").replaceChildren(...buildQuests(p).map((q) => {
      const card = el("div", "quest" + (q.done ? " done" : ""));
      card.tabIndex = 0;
      card.setAttribute("role", "button");
      const ico = el("span", "quest-ico");
      ico.append(icon(q.done ? "check" : q.icon));
      const top = el("div", "quest-top");
      top.append(ico, el("b", null, q.title));
      const bar = el("div", "bar");
      const fill = el("i");
      fill.style.width = "0%";
      bar.append(fill);
      requestAnimationFrame(() => requestAnimationFrame(() => {
        fill.style.width = Math.max(0, Math.min(1, q.cur / (q.max || 1))) * 100 + "%";
      }));
      const count = el("div", "count-line");
      count.append(el("span", null, num(q.cur) + " / " + num(q.max) + (q.unit ? " " + q.unit : "")), el("span", "chip", q.chip));
      card.append(top, el("div", "line", q.line), bar, count, el("div", "how", q.how));
      const toggle = () => card.classList.toggle("open");
      card.addEventListener("click", toggle);
      card.addEventListener("keydown", (ev) => {
        if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); toggle(); }
      });
      return card;
    }));
  }

  function renderJourney(p) {
    const lv = p.level;
    const prize = Object.fromEntries(p.rewards.map((r) => [r.level, r]));
    const show = (L, li) => {
      document.querySelectorAll(".stop.sel").forEach((n) => n.classList.remove("sel"));
      li.classList.add("sel");
      const bits = [];
      if (L.level < lv.level) bits.push("You passed " + L.name + ".");
      else if (L.level === lv.level) bits.push("You are here: " + L.name + ". " +
        (lv.next === null ? "This is the top." : num(lv.next - lv.xp) + " XP to the next level."));
      else bits.push(L.name + " needs " + num(L.xp) + " XP in total. You need " + num(Math.max(0, L.xp - lv.xp)) + " more.");
      const r = prize[L.level];
      if (r) bits.push("Reward: " + r.title + ". " + (r.state === "proposed" ? "Proposed, not promised. Founders decide."
        : STATE_TEXT[r.state] + "."));
      $("path-detail").textContent = bits.join(" ");
    };
    let current = null;
    $("path").replaceChildren(...p.levels.map((L) => {
      const state = L.level < lv.level ? "past" : L.level === lv.level ? "now" : "ahead";
      const li = el("li", "stop " + state);
      li.tabIndex = 0;
      const node = el("span", "node");
      if (state === "past") node.append(icon("check")); else node.textContent = L.level;
      li.append(node, el("b", null, L.name), el("span", "xp", num(L.xp) + " XP"));
      if (prize[L.level]) {
        const chip = el("span", "prize");
        chip.append(icon("gift"), document.createTextNode("Reward"));
        li.append(chip);
      }
      li.addEventListener("click", () => show(L, li));
      li.addEventListener("keydown", (ev) => {
        if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); show(L, li); }
      });
      if (state === "now") current = [L, li];
      return li;
    }));
    if (current) show(current[0], current[1]);
  }

  function renderPlay() {
    const r = (profile && profile.rules) || { task_xp: 100, daily_task_cap: 3, badge_xp: 500 };
    const steps = [
      ["Do the work", "Finish your tasks in Daily Standup and tick them done."],
      ["A teammate confirms", "The person who gave you the task taps Confirm on their profile page. Vidit or Kshitij can confirm too. Nobody confirms their own work."],
      ["You earn XP", r.task_xp + " XP for each confirmed task, up to " + r.daily_task_cap + " tasks a day (" + r.task_xp * r.daily_task_cap + " XP)."],
      ["Level up", "XP fills your bar. There are 8 levels, from Starter to Legend. Levels 6, 7 and 8 have proposed rewards that founders must approve."],
      ["Collect badges", "Some badges unlock by themselves, like finishing 100 tasks. Others are awarded by founders and give " + r.badge_xp + " XP."],
      ["Tap everything", "Tap a number, a quest, a badge or a level to see what it means."],
    ];
    $("play-steps").replaceChildren(...steps.map(([title, text]) => {
      const li = el("li");
      const words = el("div");
      words.append(el("b", null, title), el("span", null, text));
      li.append(words);
      return li;
    }));
  }

  const STATE_TEXT = {
    proposed: "Proposed", locked: "Locked", eligible: "Eligible, waiting for approval",
    approved: "Approved", declined: "Declined",
  };

  const toGo = (p, r) => {
    const need = p.levels.find((l) => l.level === r.level);
    return need ? Math.max(0, need.xp - p.level.xp) : 0;
  };

  function renderRewards(p) {
    const next = p.rewards.find((r) => r.state !== "approved" && r.state !== "declined");
    const box = $("next-reward");
    box.replaceChildren();
    const words = el("div", "ticket-words");
    if (next) {
      const left = toGo(p, next);
      words.append(el("span", "tag", "Next Reward"), el("b", null, next.title),
        el("p", null, "At level " + next.level + (left ? ", " + num(left) + " XP to go" : ", reached")),
        el("p", "state", next.state === "proposed" ? "Proposed, not promised yet" : STATE_TEXT[next.state]));
      const lock = el("span", "lock");
      lock.append(icon("lock"));
      box.append(art(el("div", "art"), "reward-" + next.level + ".png"), words, lock);
    } else {
      words.append(el("b", null, "All rewards decided"));
      box.append(words);
    }
    $("track").replaceChildren(...p.rewards.map((r) => {
      const current = next && r.level === next.level;
      const li = el("li", "step " + r.state + (current ? " current" : ""));
      const node = el("span", "node");
      if (r.state === "approved") node.append(icon("check"));
      else if (!current) node.append(icon("lock"));
      li.title = STATE_TEXT[r.state];
      li.append(node, el("b", null, "LVL " + r.level), el("span", null, r.title));
      return li;
    }));
  }

  // "View All": the full list with the detail the compact cards leave out.
  function showAll(kind) {
    if (!profile) return;
    let rows = [];
    if (kind === "badges") {
      rows = profile.badges.map((b) => {
        const earned = profile.view === "public" || b.earned;
        return [b.name, [b.description, badgeStatus(b, earned), b.reason].filter(Boolean).join(". ")];
      });
    } else if (profile.rewards) {
      rows = profile.rewards.map((r) => {
        const left = toGo(profile, r);
        return ["Level " + r.level + ": " + r.title,
          STATE_TEXT[r.state] + (left ? ", " + num(left) + " XP to go" : ", level reached")];
      });
      rows.push(["How rewards work", "Founders approve each one. Proposed rewards are not promised."]);
    }
    if (!rows.length) rows = [["Nothing to show yet", "Rewards are shown on your own profile."]];
    $("all-title").textContent = kind === "badges" ? "Achievements" : "Rewards & Unlocks";
    $("all-list").replaceChildren(...rows.map(([title, detail]) => {
      const li = el("li");
      const text = el("div");
      text.append(el("div", null, title), el("div", "small", detail));
      li.append(text);
      return li;
    }));
    $("all").showModal();
  }

  function renderLog(p) {
    const rows = p.xp_log.map((e) => {
      const li = el("li");
      const text = el("div");
      text.append(el("div", e.voided_reason ? "voided" : null, e.title + " (+" + e.points + " XP)"),
        el("div", "small", e.awarded_on + ", confirmed by " + e.confirmed_by +
          (e.voided_reason ? ". Voided: " + e.voided_reason : e.points ? "" : ". Daily limit reached")));
      li.append(text);
      if (p.view === "approver" && !e.voided_reason) {
        const form = el("form", "inline");
        const reason = el("input");
        reason.placeholder = "Reason to void";
        reason.setAttribute("aria-label", "Reason to void");
        reason.maxLength = 200;
        const button = el("button", "ghost", "Void");
        form.append(reason, button);
        form.addEventListener("submit", (ev) => {
          ev.preventDefault();
          act(button, () => send("/api/profile/xp/" + e.id + "/void", { reason: reason.value }));
        });
        li.append(form);
      }
      return li;
    });
    $("log-list").replaceChildren(...(rows.length ? rows : [el("li", "small", "No XP yet.")]));
  }

  function renderHow(p) {
    const r = p.rules;
    $("how-list").replaceChildren(...[
      "Finish a task a teammate assigned to you. They confirm it, or Vidit or Kshitij do.",
      "Each confirmed task gives " + r.task_xp + " XP, for up to " + r.daily_task_cap + " tasks a day.",
      "Tasks can be confirmed for " + r.confirm_days + " days. Nobody can confirm their own work.",
      "Tasks you add yourself count in your stats but give no XP.",
      "Badges awarded by founders give " + r.badge_xp + " XP. Automatic badges give none.",
      "Rewards need founder approval. Proposed rewards are not promised.",
      "Colleagues see your photo, name, role, line, level and badges. Founders can also see your numbers.",
      p.launch_date ? "XP counts work finished from " + p.launch_date + "." : "XP has not started yet.",
    ].map((t) => el("li", null, t)));
  }

  function renderAward(p) {
    const open = p.view === "approver"
      ? p.badges.filter((b) => !b.auto && !b.earned) : [];
    $("award-card").hidden = !open.length;
    $("award-code").replaceChildren(...open.map((b) => {
      const o = el("option", null, b.name);
      o.value = b.code;
      return o;
    }));
  }

  async function loadConfirmations() {
    const { items } = await api("/api/profile/confirmations");
    $("confirm-list").replaceChildren(...items.map((i) => {
      const li = el("li");
      const text = el("div");
      text.append(el("div", null, i.title),
        el("div", "small", i.name + ", done " + i.done_date + ", assigned by " + i.assigner_name));
      const yes = el("button", null, "Confirm");
      const no = el("button", "ghost", "Dismiss");
      const body = (action) => ({ user_id: i.user_id, task_key: i.task_key, action });
      yes.addEventListener("click", () => act(yes, () => send("/api/profile/confirm", body("confirm"))));
      twoTap(no, (b) => act(b, () => send("/api/profile/confirm", body("dismiss"))));
      li.append(text, yes, no);
      return li;
    }));
    return items.length;
  }

  async function loadApprovals() {
    const { eligible } = await api("/api/profile/admin");
    $("approve-list").replaceChildren(...eligible.map((r) => {
      const li = el("li");
      const yes = el("button", null, "Approve");
      const no = el("button", "ghost", "Decline");
      const decide = (button, approve) => act(button, () =>
        send("/api/profile/rewards/decide", { user_id: r.user_id, level: r.level, approve }));
      twoTap(yes, (b) => decide(b, true));
      twoTap(no, (b) => decide(b, false));
      li.append(el("div", null, r.name + ": " + r.title + " (level " + r.level + ")"), yes, no);
      return li;
    }));
    return eligible.length;
  }

  function renderViewer(me) {
    let stored = {};
    try { stored = JSON.parse(localStorage.getItem("agency_portal_user") || "{}"); } catch (e) { /* none */ }
    $("avatar-initials").textContent = initials(stored.user_name || me.name || "");
    const picture = $("avatar-photo");
    if (me.photo) {
      picture.onload = () => { picture.hidden = false; };
      picture.src = me.photo;
    }
    const open = me.stats ? me.stats.month.in_progress + me.stats.month.pending : 0;
    $("mission-count").textContent = open;
    $("mission-count").hidden = !open;
  }

  // ---- live game layer: raid, feed, kudos, week, title ----
  let game = null, feedTop = "";

  const whenLabel = (d) => {
    const yesterday = new Date(Date.now() - 864e5).toLocaleDateString("en-CA", { timeZone: "Asia/Kolkata" });
    return d === todayIST() ? "Today" : d === yesterday ? "Yesterday" : d;
  };

  function renderRaid(g, p) {
    const r = g.raid;
    $("raid-card").hidden = false;
    $("raid-card").classList.toggle("defeated", r.defeated);
    $("raid-name").textContent = r.boss;
    $("raid-blurb").textContent = r.blurb;
    $("raid-emblem").textContent = r.boss.split(" ").map((w) => w[0]).join("");
    $("raid-week").textContent = "Week of " + r.week_start;
    const left = r.target - r.hits;
    $("raid-hp").style.width = (r.defeated ? 0 : 100 * left / r.target) + "%";
    $("raid-count").textContent = r.defeated
      ? "Defeated. The team landed " + r.total_hits + " hits."
      : left + " HP left of " + r.target;
    $("raid-meta").textContent = (r.defeated ? "Boss down for this week. " : r.days_left + " day" + (r.days_left === 1 ? "" : "s") + " left. ")
      + "You landed " + r.mine + " hit" + (r.mine === 1 ? "" : "s") + ".";
    $("raid-history").replaceChildren(...r.history.map((h) =>
      el("li", h.defeated ? "won" : "", h.boss + (h.defeated ? ", beaten" : ", got away"))));

    // New hits since this person last looked: shake the boss and say so.
    const key = "lumina_raid_" + p.viewer_id;
    let seen = null;
    try { seen = JSON.parse(localStorage.getItem(key)); } catch (e) { seen = null; }
    try { localStorage.setItem(key, JSON.stringify({ week: r.week_start, total: r.total_hits })); } catch (e) { /* none */ }
    if (seen && seen.week === r.week_start && r.total_hits > seen.total) {
      const n = r.total_hits - seen.total;
      const emblem = $("raid-emblem");
      emblem.classList.remove("hit");
      void emblem.offsetWidth;
      emblem.classList.add("hit");
      toast(r.defeated && seen.total < r.target ? "The team beat " + r.boss + "!" : "The team hit " + r.boss + " " + n + " more time" + (n === 1 ? "" : "s"));
      if (r.defeated && seen.total < r.target) confetti(60);
    }
  }

  function renderFeed(g) {
    const items = g.feed;
    const keyOf = (i) => i.date + "|" + i.text;
    const fresh = feedTop ? items.findIndex((i) => keyOf(i) === feedTop) : 0;
    $("feed-card").hidden = false;
    $("feed").replaceChildren(...(items.length ? items.map((i, n) => {
      const li = el("li", "f-" + i.kind + (feedTop && (fresh === -1 ? n < 3 : n < fresh) ? " fresh" : ""));
      const words = el("div", null, i.text);
      words.append(el("small", null, whenLabel(i.date)));
      li.append(words);
      return li;
    }) : [el("li", "small", "Nothing yet. Level-ups, badges and kudos show up here.")]));
    feedTop = items.length ? keyOf(items[0]) : "";
  }

  function renderWeek(g) {
    if (!g.week) return;
    const label = { in: "In", today: "", missed: "Missed", later: "", off: "Off", leave: "Leave" };
    $("week").replaceChildren(...g.week.map((d) => {
      const li = el("li", d.state);
      const dot = el("span", "dot");
      if (d.state === "in") dot.append(icon("check")); else dot.textContent = label[d.state];
      li.append(el("b", null, d.day), dot);
      return li;
    }));
  }

  function renderKudos(g, p) {
    const own = p.view === "own";
    $("kudos-card").hidden = false;
    $("kudos-title").textContent = own ? "Kudos you received" : "Give kudos to " + p.name;
    $("kudos-send").hidden = own;
    $("kudos-list").hidden = !own;
    if (own) {
      $("kudos-sub").textContent = g.kudos_week + " this week. Kudos give no XP, they are just a thank you.";
      $("kudos-list").replaceChildren(...(g.kudos_received.length ? g.kudos_received.map((k) => {
        const li = el("li");
        li.append(el("div", null, k.from + ": " + k.tag), el("div", "small", whenLabel(k.date)));
        return li;
      }) : [el("li", "small", "None yet. When a teammate sends one, it shows here.")]));
      return;
    }
    $("kudos-sub").textContent = g.kudos_week + " this week. You have " + g.kudos_left + " left today. Kudos give no XP.";
    $("kudos-send").replaceChildren(...g.kudos_tags.map((tag) => {
      const b = el("button", null, tag);
      b.disabled = g.kudos_left < 1;
      b.addEventListener("click", async () => {
        b.disabled = true;
        try {
          await send("/api/profile/kudos", { to: p.user_id, tag });
          toast("Kudos sent to " + p.name);
          confetti(18);
          await refreshGame();
        } catch (e) { say(e.message); b.disabled = false; }
      });
      return b;
    }));
  }

  function renderTitle(g, p) {
    $("title-chip").textContent = g.title;
    $("title-chip").hidden = !g.title;
    $("title-edit").hidden = p.view !== "own";
    $("title-edit").textContent = g.title ? "Change title" : "Choose a title";
    document.querySelector(".portrait").dataset.frame = g.frame;
  }

  async function refreshGame() {
    if (!profile) return;
    const g = await api("/api/profile/game" + (target ? "?u=" + encodeURIComponent(target) : ""));
    game = g;
    renderRaid(g, profile);
    renderFeed(g);
    renderWeek(g);
    renderKudos(g, profile);
    renderTitle(g, profile);
  }

  $("title-edit").addEventListener("click", () => {
    if (!game || !game.titles) return;
    const pick = async (title) => {
      try { await send("/api/profile/title", { title }); $("titles-dialog").close(); await refreshGame(); }
      catch (e) { say(e.message); }
    };
    const none = el("button", game.title ? "" : "on", "No title");
    none.addEventListener("click", () => pick(""));
    $("titles-list").replaceChildren(none, ...game.titles.map((t) => {
      const b = el("button", t === game.title ? "on" : "", t);
      b.addEventListener("click", () => pick(t));
      return b;
    }));
    $("titles-dialog").showModal();
  });
  $("titles-close").addEventListener("click", () => $("titles-dialog").close());
  setInterval(() => { if (!document.hidden) refreshGame().catch(() => {}); }, 45000);

  async function load() {
    const p = await api("/api/profile" + (target ? "?u=" + encodeURIComponent(target) : ""));
    profile = p;
    const mine = p.view === "own";
    const numbers = p.view !== "public";
    const seen = readSeen(p);
    renderHero(p, seen.before);
    renderBadges(p);
    document.querySelectorAll(".private").forEach((n) => { n.hidden = !numbers; });
    $("how").hidden = !numbers;
    if (numbers) {
      renderStats(p.stats, p.rank);
      renderQuests(p);
      renderJourney(p);
      renderRewards(p);
      renderLog(p);
      renderHow(p);
    }
    renderAward(p);
    if (mine) renderViewer(p);
    else api("/api/profile").then(renderViewer).catch(() => {});

    const waiting = await loadConfirmations();
    const decisions = p.viewer_is_approver ? await loadApprovals() : 0;
    if (p.viewer_is_approver) {
      $("confirm-card").querySelector("p").textContent =
        "Finished work that was assigned by a teammate. Founders can confirm any of it, except their own.";
    }
    $("confirm-card").hidden = !(mine && waiting);
    $("approve-card").hidden = !(mine && decisions);
    const total = waiting + decisions;
    $("bell-count").textContent = total;
    $("bell-count").hidden = !total;
    celebrate(p, seen);
    firstLoad = false;
    refreshGame().catch(() => {});
  }

  $("bell").addEventListener("click", () => {
    const total = Number($("bell-count").textContent) || 0;
    if (!total) { say("Nothing is waiting for you."); return; }
    if (profile && profile.view !== "own") { location.href = "profile.html#confirm-card"; return; }
    const card = $("confirm-card").hidden ? $("approve-card") : $("confirm-card");
    card.scrollIntoView({ behavior: "smooth" });
  });

  $("quote-edit").addEventListener("click", () => {
    $("quote-input").value = profile.quote;
    $("quote-form").hidden = false;
    $("quote-edit").hidden = true;
    $("quote-input").focus();
  });
  $("quote-cancel").addEventListener("click", () => {
    $("quote-form").hidden = true;
    $("quote-edit").hidden = false;
  });
  $("quote-form").addEventListener("submit", (ev) => {
    ev.preventDefault();
    act($("quote-form").querySelector("button"), async () => {
      await send("/api/profile/quote", { quote: $("quote-input").value });
      $("quote-form").hidden = true;
    });
  });

  $("photo-edit").addEventListener("click", () => $("photo-file").click());
  $("photo-file").addEventListener("change", () => {
    const file = $("photo-file").files[0];
    if (!file) return;
    const form = new FormData();
    form.append("photo", file);
    act($("photo-edit"), () => api("/api/profile/photo", { method: "POST", body: form }));
    $("photo-file").value = "";
  });

  $("award-form").addEventListener("submit", (ev) => {
    ev.preventDefault();
    act($("award-form").querySelector("button"), async () => {
      await send("/api/profile/badges", {
        user_id: profile.user_id, code: $("award-code").value, reason: $("award-reason").value,
      });
      $("award-reason").value = "";
    });
  });

  function showMatches() {
    const q = $("search").value.trim().toLowerCase();
    const found = q ? people.filter((p) => p.name.toLowerCase().includes(q)).slice(0, 6) : [];
    $("search-results").replaceChildren(...found.map((p) => {
      const li = el("li");
      const a = el("a", null, p.name + (p.role ? ", " + p.role : ""));
      a.href = "profile.html?u=" + encodeURIComponent(p.user_id);
      li.append(a);
      return li;
    }));
    $("search-results").hidden = !found.length;
  }
  $("search").addEventListener("input", showMatches);
  function popover(toggle, box, onOpen) {
    const set = (open) => {
      $(box).hidden = !open;
      $(toggle).setAttribute("aria-expanded", String(open));
    };
    $(toggle).addEventListener("click", () => {
      const open = $(box).hidden;
      set(open);
      if (open && onOpen) onOpen();
    });
    document.addEventListener("click", (ev) => {
      if (!$(box).contains(ev.target) && !$(toggle).contains(ev.target)) set(false);
    });
    document.addEventListener("keydown", (ev) => { if (ev.key === "Escape") set(false); });
  }
  popover("search-toggle", "search-box", () => $("search").focus());
  popover("menu-toggle", "menu");
  $("logout").addEventListener("click", () => { if (window.authLogout) window.authLogout(); });
  document.querySelectorAll("[data-open]").forEach((b) =>
    b.addEventListener("click", () => showAll(b.dataset.open)));
  $("nav-rewards").addEventListener("click", (ev) => { ev.preventDefault(); showAll("rewards"); });
  $("all-close").addEventListener("click", () => $("all").close());
  $("detail-close").addEventListener("click", () => $("detail").close());
  $("play-close").addEventListener("click", () => $("play").close());
  $("play-open").addEventListener("click", () => {
    renderPlay();
    $("play").showModal();
    $("play-open").classList.remove("new");
    try { localStorage.setItem("lumina_profile_played", "1"); } catch (e) { /* none */ }
  });
  try { if (!localStorage.getItem("lumina_profile_played")) $("play-open").classList.add("new"); } catch (e) { /* none */ }

  art(document.querySelector(".banner"), "banner.jpg");
  art(document.querySelector(".side-art"), "mountain.png");
  load()
    .then(() => {
      if (location.hash === "#confirm-card") $("confirm-card").scrollIntoView();
    })
    .catch((e) => say(e.message));
  api("/api/profile/people").then((d) => { people = d.people; }).catch(() => {});
})();
