/**
 * attendance-notice.js -- the next-day reminder for no login, a half day or no
 * check-out (backend/attendance_notice.py). One card per day in the bottom-left
 * corner until the person taps "Got it". Loaded by auth.js after sign-in.
 * Never blocks the page: failures are silent.
 */
(function () {
  const API = (location.hostname === "localhost" || location.hostname === "127.0.0.1")
    ? "http://localhost:5000" : location.origin;
  let box = null;

  function ensureBox() {
    if (box) return box;
    const css = document.createElement("style");
    css.textContent = `
      #an-box{position:fixed;left:16px;bottom:16px;z-index:29100;display:flex;flex-direction:column;gap:10px;
        width:min(340px,calc(100vw - 32px));max-height:70vh;overflow:auto;font-family:inherit}
      .an-card{border-radius:12px;padding:14px;background:var(--s1,#17171c);color:var(--txt,var(--text,#ececf1));
        border:1px solid var(--bdr,var(--border,#2c2c35));border-left:3px solid var(--acc,var(--accent,#f97316));
        box-shadow:0 10px 34px rgba(0,0,0,.45)}
      .an-kick{font-size:11px;letter-spacing:.07em;text-transform:uppercase;opacity:.6;margin-bottom:5px}
      .an-text{font-size:13px;line-height:1.5;white-space:pre-line;word-break:break-word}
      .an-row{display:flex;gap:8px;margin-top:12px}
      .an-row a,.an-row button{flex:1;padding:8px 10px;border-radius:8px;font-family:inherit;font-size:13px;
        font-weight:600;cursor:pointer;text-align:center;text-decoration:none;
        border:1px solid var(--bdr,var(--border,#2c2c35));background:transparent;color:inherit}
      .an-row button{background:var(--acc,var(--accent,#f97316));border-color:transparent;color:#fff}
      .an-row button:disabled{opacity:.55;cursor:default}
      @media (max-width:760px){#an-box{top:12px;bottom:auto;max-height:45vh}}`;
    document.head.appendChild(css);
    box = document.createElement("div");
    box.id = "an-box";
    document.body.appendChild(box);
    return box;
  }

  function addCard(notice) {
    const card = document.createElement("div");
    card.className = "an-card";
    card.innerHTML = `
      <div class="an-kick">Attendance reminder</div>
      <div class="an-text"></div>
      <div class="an-row"><a href="leave.html">Open Calendar</a><button type="button">Got it</button></div>`;
    card.querySelector(".an-text").textContent = notice.message;
    if (notice.title) card.querySelector(".an-kick").textContent = notice.title;
    const button = card.querySelector("button");
    button.addEventListener("click", async () => {
      button.disabled = true;
      try {
        const r = await fetch(`${API}${notice.seen_url || `/api/attendance-notices/${notice.id}/seen`}`,
          { method: "POST", credentials: "include" });
        // 404 = already closed in another tab: the card should go either way
        if (r.ok || r.status === 404) {
          card.remove();
          if (box && !box.children.length) { box.remove(); box = null; }
          return;
        }
      } catch (e) { /* let them try again */ }
      button.disabled = false;
    });
    ensureBox().appendChild(card);
  }

  async function load() {
    try {
      const r = await fetch(`${API}/api/attendance-notices`, { credentials: "include" });
      if (r.ok) ((await r.json()).notices || []).forEach(addCard);
    } catch (e) {
      console.warn("[attendance-notice] check failed:", e.message);
    }
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", load);
  else load();
})();
