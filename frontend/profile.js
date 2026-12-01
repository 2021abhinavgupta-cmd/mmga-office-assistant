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
    $("role").textContent = p.role;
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

    $("level").textContent = "Level " + p.level.level + " " + p.level.name;
    $("xp").hidden = p.view === "public";
    if (p.view !== "public") {
      const lv = p.level;
      const share = lv.next === null ? 1 : (lv.xp - lv.floor) / (lv.next - lv.floor);
      $("xp-fill").style.width = Math.max(0, Math.min(1, share)) * 100 + "%";
      $("xp-text").textContent = lv.next === null
        ? num(lv.xp) + " XP, top level" : num(lv.xp) + " / " + num(lv.next) + " XP";
    }
  }

  function renderStats(s, rank) {
    const cells = [
      [num(s.missions), "Missions completed"],
      [s.on_time_pct === null ? "-" : s.on_time_pct + "%", "On-time delivery"],
      [num(s.streak), "Day streak"],
      [rank ? "#" + rank : "-", "Team rank this month"],
    ];
    $("stats").replaceChildren(...cells.map(([value, label]) => {
      const box = el("div", "stat");
      box.append(el("b", null, value), el("span", null, label));
      return box;
    }));

    const m = s.month;
    $("ring").style.background = "conic-gradient(var(--orange) " + m.pct + "%, #cdbfa4 0)";
    $("ring-pct").textContent = m.pct + "%";
    $("ring-text").textContent = m.done + "/" + m.total + " missions";
    $("ring-legend").replaceChildren(...[
      ["Completed " + m.done, "var(--orange)"],
      ["In progress " + m.in_progress, "var(--purple)"],
      ["Pending " + m.pending, "#8d8271"],
    ].map(([text, colour]) => {
      const li = el("li", null, text);
      li.style.setProperty("--c", colour);
      return li;
    }));
  }

  function renderBadges(p) {
    const list = p.badges.map((b) => {
      const earned = p.view === "public" || b.earned;
      const card = el("div", "badge" + (earned ? "" : " locked"));
      card.append(art(el("div", "art"), "badge-" + b.code + ".png"),
        el("strong", null, b.name), el("p", null, b.description));
      let status = earned ? "Earned" : b.auto ? b.current + " of " + b.target : "Awarded by founders";
      card.append(el("em", null, status));
      if (b.reason) card.append(el("p", null, b.reason));
      return card;
    });
    $("badges").replaceChildren(...(list.length ? list : [el("p", "small", "No badges yet.")]));
  }

  const STATE_TEXT = {
    proposed: "Proposed", locked: "Locked", eligible: "Eligible, waiting for approval",
    approved: "Approved", declined: "Declined",
  };

  function renderRewards(p) {
    const next = p.rewards.find((r) => r.state !== "approved" && r.state !== "declined");
    const box = $("next-reward");
    box.replaceChildren();
    const words = el("div");
    if (next) {
      const need = p.levels.find((l) => l.level === next.level);
      const left = need ? Math.max(0, need.xp - p.level.xp) : 0;
      words.append(el("span", "tag", "Next reward"), el("b", null, next.title),
        el("p", "small", "Level " + next.level + (left ? ", " + num(left) + " XP to go" : ", level reached")));
      if (next.state === "proposed") {
        words.append(el("p", "small", "Proposed only. Not promised until the founders confirm it."));
      }
      box.append(art(el("div", "art"), "reward-" + next.level + ".png"), words);
    } else {
      words.append(el("b", null, "All rewards decided"));
      box.append(words);
    }
    $("track").replaceChildren(...p.rewards.map((r) => {
      const li = el("li", "step " + r.state + (next && r.level === next.level ? " next-up" : ""));
      li.append(art(el("div", "art"), "reward-" + r.level + ".png"),
        el("div", null, "Level " + r.level + ": " + r.title), el("span", "tag", STATE_TEXT[r.state]));
      return li;
    }));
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
  document.addEventListener("click", (ev) => {
    if (!ev.target.closest(".search")) $("search-results").hidden = true;
  });

  art(document.querySelector(".banner"), "banner.jpg");
  art(document.querySelector(".side-art"), "mountain.png");
  load()
    .then(() => {
      if (location.hash === "#confirm-card") $("confirm-card").scrollIntoView();
    })
    .catch((e) => say(e.message));
  api("/api/profile/people").then((d) => { people = d.people; }).catch(() => {});
})();
