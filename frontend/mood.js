/**
 * mood.js -- once a day, after checking in, every person picks how they feel.
 * A card sits in the bottom-right corner of every Lumina page until they
 * answer; it has no close button. After answering it shrinks to a small pill in
 * the same corner; click it to change the mood any time that day (Noorish is
 * told on every change). Loaded by auth.js.
 * Never blocks the page: failures are silent.
 */
(function () {
  const API = (location.hostname === "localhost" || location.hostname === "127.0.0.1")
    ? "http://localhost:5000" : location.origin;
  const POLL_MS = 45 * 1000;
  const MOODS = [["awesome", "🤩", "Awesome"], ["happy", "😊", "Happy"], ["mid", "😐", "Mid"],
                 ["sad", "😞", "Sad"], ["stressed", "😫", "Stressed"]];
  let card = null;
  let pill = null;
  let current = null;      // today's answered mood (null until answered)
  let currentWhy = "";
  let slot = "morning";    // "evening" from 17:30 IST: a second check-in, answered separately

  function css() {
    if (document.getElementById("mood-css")) return;
    const s = document.createElement("style");
    s.id = "mood-css";
    s.textContent = `
      #mood-card{position:fixed;right:16px;bottom:16px;z-index:29500;width:min(350px,calc(100vw - 32px));
        border-radius:12px;padding:14px;background:var(--s1,#17171c);color:var(--txt,var(--text,#ececf1));
        border:1px solid var(--bdr,var(--border,#2c2c35));border-left:3px solid var(--acc,var(--accent,#f97316));
        box-shadow:0 10px 34px rgba(0,0,0,.45);font-family:inherit}
      #mood-card .m-kick{font-size:11px;letter-spacing:.07em;text-transform:uppercase;opacity:.6;margin-bottom:5px}
      #mood-card .m-title{font-size:14px;font-weight:600}
      #mood-card .m-row{display:flex;gap:6px;margin-top:12px}
      #mood-card .m-mood{width:100%;font-size:24px;line-height:1;padding:8px 0;border-radius:10px;cursor:pointer;
        background:transparent;border:1px solid var(--bdr,var(--border,#2c2c35))}
      #mood-card .m-mood:hover{border-color:var(--acc,var(--accent,#f97316))}
      #mood-card .m-mood:disabled{opacity:.5;cursor:default}
      #mood-card .m-mood.m-on{border-color:var(--acc,var(--accent,#f97316));background:rgba(249,115,22,.16)}
      #mood-card .m-lab{font-size:10px;opacity:.65;margin-top:4px}
      #mood-card .m-why{width:100%;margin-top:12px;padding:9px 11px;border-radius:10px;font:inherit;font-size:13px;
        background:transparent;color:inherit;border:1px solid var(--bdr,var(--border,#2c2c35));outline:none}
      #mood-card .m-why:focus{border-color:var(--acc,var(--accent,#f97316))}
      #mood-card .m-hint{font-size:11px;opacity:.55;margin-top:6px}
      #mood-card .m-x{position:absolute;top:6px;right:10px;font-size:20px;line-height:1;padding:0 4px;
        border:0;background:transparent;color:inherit;opacity:.6;cursor:pointer}
      #mood-pill{position:fixed;right:16px;bottom:16px;z-index:28500;display:flex;align-items:center;gap:6px;
        padding:6px 12px;border-radius:999px;cursor:pointer;font:inherit;font-size:12px;
        background:var(--s1,#17171c);color:var(--txt,var(--text,#ececf1));
        border:1px solid var(--bdr,var(--border,#2c2c35));box-shadow:0 4px 16px rgba(0,0,0,.35)}
      #mood-pill:hover{border-color:var(--acc,var(--accent,#f97316))}`;
    document.head.appendChild(s);
  }

  function hideCard() { if (card) { card.remove(); card = null; } }
  function hidePill() { if (pill) { pill.remove(); pill = null; } }

  function showPill() {
    if (!current) return;
    css();
    hideCard();
    const label = (MOODS.find(m => m[0] === current) || [])[1] || "";
    if (pill) { pill.firstChild.textContent = label; return; }
    pill = document.createElement("div");
    pill.id = "mood-pill";
    pill.title = "Change how you feel today";
    pill.innerHTML = `<span style="font-size:16px">${label}</span><span>Mood &middot; change</span>`;
    pill.addEventListener("click", () => build(true));
    document.body.appendChild(pill);
  }

  function build(changing) {
    css();
    hideCard();
    hidePill();
    card = document.createElement("div");
    card.id = "mood-card";
    card.innerHTML = `
      ${changing ? '<button type="button" class="m-x" id="mood-x" aria-label="Close">&times;</button>' : ""}
      <div class="m-kick">${changing ? "Update your mood" : (slot === "evening" ? "Evening check-in" : "Daily check-in")}</div>
      <div class="m-title">${changing ? "Changed how you feel?" : (slot === "evening" ? "How are you feeling now?" : "How are you feeling today?")}</div>
      <div class="m-row">${MOODS.map(([k, e, l]) =>
        `<div style="flex:1;text-align:center"><button type="button" class="m-mood${changing && current === k ? " m-on" : ""}" data-m="${k}">${e}</button><div class="m-lab">${l}</div></div>`).join("")}
      </div>
      <input class="m-why" id="mood-why" type="text" maxlength="300" autocomplete="off"
        placeholder="Why? (optional, type a short reason)">
      <div class="m-hint">${changing ? "Tap a mood to save. Noorish is told when it changes."
                                    : "Type a reason first if you like, then tap how you feel."}</div>`;
    card.querySelectorAll(".m-mood").forEach(b =>
      b.addEventListener("click", () => answer(b.getAttribute("data-m"))));
    document.body.appendChild(card);
    if (changing) {
      document.getElementById("mood-why").value = currentWhy || "";
      document.getElementById("mood-x").addEventListener("click", showPill);
    }
  }

  async function answer(mood) {
    if (card) card.querySelectorAll(".m-mood").forEach(b => { b.disabled = true; });
    const whyEl = document.getElementById("mood-why");
    const reason = whyEl ? whyEl.value.trim() : "";
    try {
      const r = await fetch(`${API}/api/mood`, {
        method: "POST", credentials: "include",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ mood, reason, slot }),
      });
      if (r.ok) {
        current = mood; currentWhy = reason;
        showPill();
        if (typeof window.loadAttendance === "function") window.loadAttendance();
        return;
      }
    } catch (e) { /* let them try again */ }
    if (card) card.querySelectorAll(".m-mood").forEach(b => { b.disabled = false; });
  }

  async function poll() {
    if (document.visibilityState === "hidden") return;
    try {
      const r = await fetch(`${API}/api/mood/today`, { credentials: "include" });
      if (!r.ok) return;
      const d = await r.json();
      const newSlot = d.slot || "morning";
      if (newSlot !== slot) {                        // the day moved on to the evening check-in
        slot = newSlot; current = null; currentWhy = ""; hideCard(); hidePill();
      }
      if (d.mood) {                                  // answered (maybe on another page)
        const changed = d.mood !== current;
        current = d.mood; currentWhy = d.reason || "";
        if (!card && (!pill || changed)) showPill(); // never close a card they're editing
        return;
      }
      current = null;
      if (d.needs_mood && !card) { hidePill(); build(false); }
    } catch (e) {
      console.warn("[mood] check failed:", e.message);
    }
  }

  function start() { poll(); setInterval(poll, POLL_MS); }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
  else start();
})();
