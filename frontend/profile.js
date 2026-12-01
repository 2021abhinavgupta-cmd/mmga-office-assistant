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

  const initials = (name) => name.split(/\s+/).map((w) => w[0] || "").join("").slice(0, 2).toUpperCase();
  const num = (n) => Number(n).toLocaleString("en-IN");

  function renderHero(p) {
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
      const share = lv.next === null ? 1 : (lv.xp - lv.floor) / (lv.next - lv.floor);
      $("xp-fill").style.width = Math.max(0, Math.min(1, share)) * 100 + "%";
      $("xp-text").textContent = lv.next === null
        ? num(lv.xp) + " XP, top level" : num(lv.xp) + " / " + num(lv.next) + " XP";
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
    $("stats").replaceChildren(...cells.map(([name, value, label]) => {
      const box = el("div", "stat");
      const words = el("div");
      words.append(el("b", null, value), el("span", null, label));
      box.append(icon(name), words);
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
      const picture = art(el("div", "art"), "badge-" + b.code + ".png");
      if (!earned) picture.append(el("em", null, badgeStatus(b, earned)));
      card.title = badgeStatus(b, earned);
      card.append(picture, el("strong", null, b.name), el("p", null, b.description));
      return card;
    });
    $("badges").replaceChildren(...(list.length ? list : [el("p", "small", "No badges yet.")]));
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

  async function load() {
    const p = await api("/api/profile" + (target ? "?u=" + encodeURIComponent(target) : ""));
    profile = p;
    const mine = p.view === "own";
    const numbers = p.view !== "public";
    renderHero(p);
    renderBadges(p);
    document.querySelectorAll(".private").forEach((n) => { n.hidden = !numbers; });
    $("how").hidden = !numbers;
    if (numbers) {
      renderStats(p.stats, p.rank);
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

  art(document.querySelector(".banner"), "banner.jpg");
  art(document.querySelector(".side-art"), "mountain.png");
  load()
    .then(() => {
      if (location.hash === "#confirm-card") $("confirm-card").scrollIntoView();
    })
    .catch((e) => say(e.message));
  api("/api/profile/people").then((d) => { people = d.people; }).catch(() => {});
})();
