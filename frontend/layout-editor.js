/* Layout editor for the designer test: a small Canva-style board.
   The candidate gets cut-out pieces and arranges them on a fixed canvas: move, resize, rotate, flip,
   lock, hide, layer (forward / backward / front / back), snap to edges and centres, undo / redo.
   Used by designer-test.html and designer-test-review.html. window.LayoutEditor.mount(host, cfg).
   cfg = { w, h, base, assets:[{id,name,w,h}], bgs:[colours], bg }.  The answer is host._cv.json(). */
(function () {
  'use strict';
  var CSS = [
    '.ct-cvbox{display:flex;flex-direction:column;gap:10px}',
    '.ct-cvprev{position:relative;width:100%;border:1px solid var(--line-box,#dcdcdc);border-radius:14px;overflow:hidden;background:#f4f4f6}',
    '.ct-cvprev .lx-pv{position:relative;overflow:hidden;margin:0 auto}',
    '.ct-cvgo{align-self:flex-start;padding:12px 22px;border:0;border-radius:99px;background:#141414;color:#fff;font:600 .95rem/1 inherit;cursor:pointer}',
    '.ct-cvgo:hover:not(:disabled){background:#fe8e1c}',
    '.ct-cvgo:disabled{opacity:.5;cursor:default}',
    '.ct-cvnote{margin:0;color:#5e5e5e;font-size:.85rem;line-height:1.4}',
    '.lx-ov{position:fixed;inset:0;z-index:20000;display:flex;flex-direction:column;background:#e9e9ee;color:#141414;font:12px/1.3 system-ui,-apple-system,Segoe UI,Roboto,sans-serif;user-select:none;-webkit-user-select:none;touch-action:none}',
    '.lx-ov *{box-sizing:border-box}',
    '.lx-top{flex:none;display:flex;align-items:center;gap:8px;padding:10px 14px;background:#141414;color:#fff;flex-wrap:wrap}',
    '.lx-top b{font-size:13px}',
    '.lx-clock{padding:5px 12px;border-radius:99px;background:#fe8e1c;color:#141414;font-weight:800;font-variant-numeric:tabular-nums}',
    '.lx-clock.warn{background:#d92d20;color:#fff}',
    '.lx-sp{flex:1}',
    '.lx-b{padding:6px 10px;border:1px solid #cfcfd6;border-radius:8px;background:#fff;color:#141414;font:600 12px/1 inherit;cursor:pointer;white-space:nowrap}',
    '.lx-b:hover:not(:disabled){background:#f1f1f4;border-color:#9a9aa6}',
    '.lx-b:disabled{opacity:.4;cursor:default}',
    '.lx-b.on{background:#141414;color:#fff;border-color:#141414}',
    '.lx-top .lx-b{background:#2a2a30;border-color:#44444c;color:#fff}',
    '.lx-top .lx-b:hover:not(:disabled){background:#3a3a42}',
    '.lx-top .lx-done{background:#fe8e1c;border-color:#fe8e1c;color:#141414}',
    '.lx-main{flex:1;min-height:0;display:flex}',
    '.lx-layers{flex:none;width:270px;display:flex;flex-direction:column;background:#fff;border-right:1px solid #d6d6dc}',
    '.lx-layers h4{margin:0;padding:12px 12px 6px;font-size:12px;letter-spacing:.05em;text-transform:uppercase;color:#5e5e5e}',
    '.lx-ll{flex:1;overflow-y:auto;padding:0 8px 8px}',
    '.lx-row{display:grid;grid-template-columns:46px 1fr;grid-template-rows:auto auto;column-gap:8px;row-gap:4px;align-items:center;padding:6px;border:1px solid transparent;border-radius:8px;cursor:pointer}',
    '.lx-row:hover{background:#f4f4f6}',
    '.lx-row.sel{background:#fff3e6;border-color:#fe8e1c}',
    '.lx-row.hid{opacity:.45}',
    '.lx-row{grid-template-columns:14px 46px 1fr;user-select:none;-webkit-user-select:none}',
    '.lx-grip{grid-row:1/3;color:#a5a5b0;font-size:14px;line-height:1;cursor:grab;touch-action:none;text-align:center}',
    '.lx-row.dragging{opacity:.35}',
    '.lx-row.dropbefore{box-shadow:0 -3px 0 #8b3dff}',
    '.lx-row.dropafter{box-shadow:0 3px 0 #8b3dff}',
    '.lx-th{grid-row:1/3;width:46px;height:36px;border-radius:5px;background:#e4e4ea center/contain no-repeat}',
    '.lx-rb{display:flex;gap:4px}',
    '.lx-nm{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:12px;font-weight:600}',
    '.lx-mini{flex:none;padding:3px 6px;border:1px solid #d6d6dc;border-radius:6px;background:#fff;font:600 11px/1 inherit;color:#141414;cursor:pointer}',
    '.lx-mini.on{background:#141414;color:#fff;border-color:#141414}',
    '.lx-lh{padding:8px 12px 12px;border-top:1px solid #eee;color:#5e5e5e;font-size:12px;line-height:1.45}',
    '.lx-wk{flex:1;min-width:0;display:flex;flex-direction:column}',
    '.lx-bar{flex:none;display:flex;gap:6px;flex-wrap:wrap;align-items:center;padding:8px 12px;background:#fff;border-bottom:1px solid #d6d6dc;min-height:48px}',
    '.lx-bar .lx-lab{color:#5e5e5e;font-size:12px;margin-right:4px}',
    '.lx-area{flex:1;min-height:0;position:relative;overflow:hidden;background:#d9d9e0}',
    '.lx-cv{position:absolute;left:0;top:0;background:#fff;box-shadow:0 0 0 1px #b9b9c2,0 10px 40px rgb(0 0 0/.18)}',
    '.lx-it{position:absolute;display:block;max-width:none;pointer-events:auto;-webkit-user-drag:none;user-select:none}',
    '.lx-sel{position:absolute;pointer-events:none;border:2px solid #8b3dff;z-index:100000}',
    '.lx-sel.locked{border-style:dashed;border-color:#8a8a94}',
    '.lx-h{position:absolute;width:12px;height:12px;margin:-6px 0 0 -6px;border:2px solid #8b3dff;border-radius:3px;background:#fff;pointer-events:auto;touch-action:none}',
    '.lx-rot{position:absolute;left:50%;top:-34px;width:22px;height:22px;margin-left:-11px;border:2px solid #8b3dff;border-radius:50%;background:#fff;pointer-events:auto;cursor:grab;touch-action:none;text-align:center;line-height:17px;font-size:13px;color:#8b3dff}',
    '.lx-lk{position:absolute;right:-2px;top:-26px;padding:2px 7px;border-radius:99px;background:#6b6b76;color:#fff;font:600 11px/1.4 inherit}',
    '.lx-g{position:absolute;background:#ff2d8a;pointer-events:none;z-index:100001}',
    '.lx-bgs{flex:none;display:flex;gap:8px;align-items:center;flex-wrap:wrap;padding:8px 12px;background:#fff;border-top:1px solid #d6d6dc}',
    '.lx-sw{width:26px;height:26px;border:2px solid #fff;border-radius:50%;box-shadow:0 0 0 1px #9a9aa6;cursor:pointer;padding:0}',
    '.lx-sw.on{box-shadow:0 0 0 2px #8b3dff}',
    '.lx-bgs input[type=color]{width:34px;height:28px;padding:0;border:1px solid #9a9aa6;border-radius:6px;background:#fff;cursor:pointer}',
    '.lx-ov.ro .lx-b:not(.lx-done),.lx-ov.ro .lx-mini{pointer-events:none;opacity:.5}',
    '@media (max-width:820px){.lx-layers{width:200px}}'
  ].join('\n');

  function injectCss() {
    if (document.getElementById('lx-css')) return;
    var s = document.createElement('style'); s.id = 'lx-css'; s.textContent = CSS; document.head.appendChild(s);
  }
  function el(tag, cls, html) { var e = document.createElement(tag); if (cls) e.className = cls; if (html != null) e.innerHTML = html; return e; }
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }
  var rnd = function (n) { return Math.round(n * 10) / 10; };

  function mount(host, cfg) {
    injectCss();
    var CW = cfg.w || 1600, CH = cfg.h || 670, base = cfg.base || '/design-assets/';
    var assets = {}; cfg.assets.forEach(function (a) { assets[a.id] = a; });
    var DEF_BG = '#aab2bb';
    var bgs = cfg.bgs || [DEF_BG, '#ffffff', '#f2f4f8', '#e6f0e6', '#fff3e0', '#14341f', '#0b0b0f', '#fe8e1c'];
    var S = { bg: cfg.bg || DEF_BG, items: [] };          // items run back -> front
    var sel = null, hist = [], hi = -1, edits = 0, locked = false, ov = null, scale = 1, drag = null, guides = [];

    /* ---------- state ---------- */
    function initial() {
      var ids = cfg.assets.map(function (a) { return a.id; });
      for (var i = ids.length - 1; i > 0; i--) { var j = Math.floor(Math.random() * (i + 1)), t = ids[i]; ids[i] = ids[j]; ids[j] = t; }
      var cols = 6, rows = Math.ceil(ids.length / cols), cw = CW / cols, ch = CH / rows;
      S.bg = cfg.bg || DEF_BG;
      S.items = ids.map(function (id, n) {
        var a = assets[id], s = Math.min((cw - 26) / a.w, (ch - 26) / a.h, 0.6), w = a.w * s, h = a.h * s;
        var c = n % cols, r = Math.floor(n / cols);
        return { id: id, x: c * cw + (cw - w) / 2, y: r * ch + (ch - h) / 2, w: w, h: h, r: 0, lock: 0, vis: 1, flip: 0 };
      });
    }
    function snap() { return JSON.stringify(S); }
    function restore(js) { S = JSON.parse(js); if (sel && !byId(sel)) sel = null; }
    function byId(id) { for (var i = 0; i < S.items.length; i++) if (S.items[i].id === id) return S.items[i]; return null; }
    function commit(counts) {
      var now = snap();
      if (hist[hi] === now) return;
      hist = hist.slice(0, hi + 1); hist.push(now); if (hist.length > 80) hist.shift(); hi = hist.length - 1;
      if (counts !== false) { edits++; host.dataset.touched = '1'; }
      refreshAll();
    }
    function undo() { if (hi > 0) { hi--; restore(hist[hi]); edits++; host.dataset.touched = '1'; refreshAll(); } }
    function redo() { if (hi < hist.length - 1) { hi++; restore(hist[hi]); edits++; host.dataset.touched = '1'; refreshAll(); } }
    function reset() { initial(); sel = null; hist = []; hi = -1; edits = 0; host.dataset.touched = '0'; commit(false); }

    function json() {
      return JSON.stringify({
        w: CW, h: CH, bg: S.bg,
        items: S.items.map(function (i) { return [i.id, rnd(i.x), rnd(i.y), rnd(i.w), rnd(i.h), rnd(i.r), i.lock ? 1 : 0, i.vis ? 1 : 0, i.flip ? 1 : 0]; })
      });
    }
    function summary() {
      var on = S.items.filter(function (i) { return i.vis; }), off = S.items.filter(function (i) { return !i.vis; });
      var lk = on.filter(function (i) { return i.lock; }).length;
      var moved = on.length;
      var line = 'Banner composed: ' + on.length + ' of ' + S.items.length + ' pieces on the canvas';
      if (off.length) line += ' (left out: ' + off.map(function (i) { return assets[i.id].name; }).join(', ') + ')';
      line += '. ' + lk + ' locked. Background ' + S.bg + '. ' + edits + ' edits.';
      return line + (moved ? '' : ' Nothing placed.');
    }

    /* ---------- the small card in the question ---------- */
    host.innerHTML = '<div class="ct-cvbox"><div class="ct-cvprev"><div class="lx-pv"></div></div>' +
      '<button type="button" class="ct-cvgo">Open the editor</button>' +
      '<p class="ct-cvnote">Opens full screen. Move, resize, rotate, flip, lock and layer the pieces, like Canva. Your clock keeps running up there. Press Done to come back, then Next.</p></div>';
    var pv = host.querySelector('.lx-pv'), goBtn = host.querySelector('.ct-cvgo');
    function paintPreview() {
      var w = host.querySelector('.ct-cvprev').clientWidth || 520, s = w / CW;
      pv.style.width = w + 'px'; pv.style.height = Math.round(CH * s) + 'px'; pv.style.background = S.bg;
      pv.innerHTML = '';
      S.items.forEach(function (i, z) {
        if (!i.vis) return;
        var im = el('img', 'lx-it'); im.src = base + i.id + '.png'; im.draggable = false; im.alt = '';
        im.style.cssText = 'left:' + i.x * s + 'px;top:' + i.y * s + 'px;width:' + i.w * s + 'px;height:' + i.h * s + 'px;z-index:' + z +
          ';transform:rotate(' + i.r + 'deg)' + (i.flip ? ' scaleX(-1)' : '') + ';pointer-events:none';
        pv.appendChild(im);
      });
    }

    /* ---------- the full screen editor ---------- */
    var cvEl, areaEl, layersEl, barEl, bgEl, clockEl, selEl, els = {};
    function open() {
      if (ov || locked) return;
      ov = el('div', 'lx-ov');
      ov.innerHTML =
        '<div class="lx-top"><b>Compose the banner</b><span class="lx-clock">--:--</span><span class="lx-sp"></span>' +
        '<button type="button" class="lx-b" data-a="undo">Undo</button><button type="button" class="lx-b" data-a="redo">Redo</button>' +
        '<button type="button" class="lx-b" data-a="reset">Start over</button><button type="button" class="lx-b lx-done" data-a="done">Done</button></div>' +
        '<div class="lx-main"><aside class="lx-layers"><h4>Layers (top = in front)</h4><div class="lx-ll"></div>' +
        '<div class="lx-lh">Click a piece to select it. Drag a row up or down to change its layer. Corners resize. The round handle rotates. Arrow keys nudge (Shift = 10). Delete hides a piece. Ctrl+Z undoes.</div></aside>' +
        '<section class="lx-wk"><div class="lx-bar"></div><div class="lx-area"><div class="lx-cv"></div></div><div class="lx-bgs"></div></section></div>';
      document.body.appendChild(ov);
      cvEl = ov.querySelector('.lx-cv'); areaEl = ov.querySelector('.lx-area'); layersEl = ov.querySelector('.lx-ll');
      barEl = ov.querySelector('.lx-bar'); bgEl = ov.querySelector('.lx-bgs'); clockEl = ov.querySelector('.lx-clock');
      ov.addEventListener('click', onClick);
      layersEl.addEventListener('pointerdown', onLayerDown);
      areaEl.addEventListener('pointerdown', onDown);
      document.addEventListener('pointermove', onMove);
      document.addEventListener('pointerup', onUp);
      document.addEventListener('pointercancel', onUp);
      document.addEventListener('keydown', onKey, true);
      window.addEventListener('resize', layout);
      ['dragstart', 'dragover', 'drop', 'contextmenu'].forEach(function (t) { ov.addEventListener(t, function (e) { e.preventDefault(); e.stopPropagation(); }, true); });
      ov._clock = setInterval(tickClock, 300); tickClock();
      buildBg(); layout(); refreshAll();
    }
    function close() {
      if (!ov) return;
      clearInterval(ov._clock);
      document.removeEventListener('pointermove', onMove); document.removeEventListener('pointerup', onUp);
      document.removeEventListener('pointercancel', onUp); document.removeEventListener('keydown', onKey, true);
      window.removeEventListener('resize', layout);
      ov.remove(); ov = null; drag = null; els = {}; selEl = null; paintPreview();
      if (host._cv) host._cv.opened = true; document.dispatchEvent(new Event('lxclosed'));
    }
    function tickClock() {
      if (!ov) return;
      var s = document.getElementById('ct-sec'), n = s ? parseInt(s.textContent, 10) : NaN;
      if (isNaN(n)) { clockEl.textContent = ''; return; }
      clockEl.textContent = Math.floor(n / 60) + ':' + ('0' + (n % 60)).slice(-2) + ' left';
      clockEl.classList.toggle('warn', n <= 30);
    }
    function layout() {
      if (!ov) return;
      var aw = areaEl.clientWidth, ah = areaEl.clientHeight, pad = 46;
      scale = Math.max(0.1, Math.min((aw - pad * 2) / CW, (ah - pad * 2) / CH));
      cvEl.style.width = CW * scale + 'px'; cvEl.style.height = CH * scale + 'px';
      cvEl.style.left = (aw - CW * scale) / 2 + 'px'; cvEl.style.top = (ah - CH * scale) / 2 + 'px';
      buildItems();
    }

    function buildBg() {
      bgEl.innerHTML = '<span class="lx-lab">Background</span>';
      bgs.forEach(function (c) { var b = el('button', 'lx-sw' + (c === S.bg ? ' on' : '')); b.type = 'button'; b.style.background = c; b.dataset.bg = c; b.title = c; bgEl.appendChild(b); });
      var inp = el('input'); inp.type = 'color'; inp.value = /^#[0-9a-f]{6}$/i.test(S.bg) ? S.bg : '#ffffff'; inp.title = 'Any colour';
      inp.addEventListener('input', function () { S.bg = inp.value; cvEl.style.background = S.bg; });
      inp.addEventListener('change', function () { commit(); });
      bgEl.appendChild(inp);
    }

    /* items on the canvas */
    function place(i, z) {
      var e = els[i.id]; if (!e) return;
      e.style.left = i.x * scale + 'px'; e.style.top = i.y * scale + 'px';
      e.style.width = i.w * scale + 'px'; e.style.height = i.h * scale + 'px';
      e.style.transform = 'rotate(' + i.r + 'deg)' + (i.flip ? ' scaleX(-1)' : '');
      e.style.zIndex = z; e.style.display = i.vis ? 'block' : 'none';
      e.style.cursor = i.lock ? 'default' : 'move';
    }
    function buildItems() {
      cvEl.querySelectorAll('.lx-it,.lx-sel,.lx-g').forEach(function (n) { n.remove(); });
      els = {}; selEl = null;
      cvEl.style.background = S.bg;
      S.items.forEach(function (i, z) {
        var e = el('img', 'lx-it'); e.src = base + i.id + '.png'; e.draggable = false; e.alt = assets[i.id].name; e.dataset.id = i.id;
        cvEl.appendChild(e); els[i.id] = e; place(i, z);
      });
      drawSel();
    }
    function drawSel() {
      if (selEl) { selEl.remove(); selEl = null; }
      var i = sel && byId(sel); if (!i || !i.vis) return;
      selEl = el('div', 'lx-sel' + (i.lock ? ' locked' : ''));
      if (i.lock) selEl.appendChild(el('span', 'lx-lk', 'Locked'));
      else {
        [['nw', 0, 0], ['n', 50, 0], ['ne', 100, 0], ['e', 100, 50], ['se', 100, 100], ['s', 50, 100], ['sw', 0, 100], ['w', 0, 50]].forEach(function (h) {
          var d = el('div', 'lx-h'); d.dataset.h = h[0]; d.style.left = h[1] + '%'; d.style.top = h[2] + '%';
          d.style.cursor = (h[0].length === 2 ? (h[0] === 'nw' || h[0] === 'se' ? 'nwse-resize' : 'nesw-resize') : (h[0] === 'n' || h[0] === 's' ? 'ns-resize' : 'ew-resize'));
          selEl.appendChild(d);
        });
        var r = el('div', 'lx-rot', '&#8635;'); r.dataset.h = 'rot'; selEl.appendChild(r);
      }
      cvEl.appendChild(selEl); placeSel(i);
    }
    function placeSel(i) {
      if (!selEl) return;
      selEl.style.left = i.x * scale + 'px'; selEl.style.top = i.y * scale + 'px';
      selEl.style.width = i.w * scale + 'px'; selEl.style.height = i.h * scale + 'px';
      selEl.style.transform = 'rotate(' + i.r + 'deg)';
    }

    function refreshAll() {
      if (ov) { buildLayers(); buildBar(); if (cvEl) { buildItems(); } buildBgOn(); ov.querySelector('[data-a=undo]').disabled = hi <= 0; ov.querySelector('[data-a=redo]').disabled = hi >= hist.length - 1; }
      paintPreview();
    }
    function buildBgOn() { if (!bgEl) return; bgEl.querySelectorAll('.lx-sw').forEach(function (b) { b.classList.toggle('on', b.dataset.bg === S.bg); }); }
    function buildLayers() {
      layersEl.innerHTML = '';
      S.items.slice().reverse().forEach(function (i) {
        var r = el('div', 'lx-row' + (sel === i.id ? ' sel' : '') + (i.vis ? '' : ' hid')); r.dataset.id = i.id;
        r.innerHTML = '<span class="lx-grip" title="Drag to change the layer order">&#8942;&#8942;</span><span class="lx-th" style="background-image:url(' + base + i.id + '.png)"></span><span class="lx-nm">' + esc(assets[i.id].name) + '</span>' +
          '<span class="lx-rb"><button type="button" class="lx-mini' + (i.lock ? ' on' : '') + '" data-l="lock" title="Lock">' + (i.lock ? 'Locked' : 'Lock') + '</button>' +
          '<button type="button" class="lx-mini' + (i.vis ? '' : ' on') + '" data-l="vis" title="Show or hide">' + (i.vis ? 'Hide' : 'Show') + '</button>' +
          '</span>';
        layersEl.appendChild(r);
      });
    }
    function buildBar() {
      var i = sel && byId(sel), d = i ? '' : ' disabled';
      barEl.innerHTML = '<span class="lx-lab">' + (i ? esc(assets[i.id].name) : 'Select a piece') + '</span>' +
        '<button type="button" class="lx-b' + (i && i.lock ? ' on' : '') + '" data-a="lock"' + d + '>' + (i && i.lock ? 'Unlock' : 'Lock') + '</button>' +
        '<button type="button" class="lx-b" data-a="front"' + d + '>To front</button><button type="button" class="lx-b" data-a="fwd"' + d + '>Forward</button>' +
        '<button type="button" class="lx-b" data-a="bwd"' + d + '>Backward</button><button type="button" class="lx-b" data-a="back"' + d + '>To back</button>' +
        '<button type="button" class="lx-b" data-a="flip"' + d + '>Flip</button><button type="button" class="lx-b" data-a="cenh"' + d + '>Centre across</button>' +
        '<button type="button" class="lx-b" data-a="cenv"' + d + '>Centre down</button><button type="button" class="lx-b" data-a="hide"' + d + '>Hide</button>';
    }

    /* ---------- actions ---------- */
    function idx(id) { for (var n = 0; n < S.items.length; n++) if (S.items[n].id === id) return n; return -1; }
    function reorder(id, to) {
      var n = idx(id); if (n < 0) return; var it = S.items.splice(n, 1)[0];
      to = Math.max(0, Math.min(S.items.length, to)); S.items.splice(to, 0, it); commit();
    }
    function act(a) {
      var i = sel && byId(sel);
      if (a === 'undo') return undo(); if (a === 'redo') return redo();
      if (a === 'reset') {
        if (!ov._sure) { ov._sure = 1; ov.querySelector('[data-a=reset]').textContent = 'Sure? Click again'; setTimeout(function () { if (ov) { ov._sure = 0; var b = ov.querySelector('[data-a=reset]'); if (b) b.textContent = 'Start over'; } }, 2500); return; }
        ov._sure = 0; reset(); return;
      }
      if (a === 'done') return close();
      if (!i) return;
      if (a === 'lock') { i.lock = i.lock ? 0 : 1; commit(); }
      else if (a === 'front') reorder(i.id, S.items.length);
      else if (a === 'back') reorder(i.id, 0);
      else if (a === 'fwd') reorder(i.id, idx(i.id) + 1);
      else if (a === 'bwd') reorder(i.id, idx(i.id) - 1);
      else if (i.lock) return;
      else if (a === 'flip') { i.flip = i.flip ? 0 : 1; commit(); }
      else if (a === 'cenh') { i.x = (CW - i.w) / 2; commit(); }
      else if (a === 'cenv') { i.y = (CH - i.h) / 2; commit(); }
      else if (a === 'hide') { i.vis = 0; sel = null; commit(); }
    }
    function onClick(e) {
      if (noClick) return;
      var b = e.target.closest('[data-a]'); if (b && !b.disabled) { act(b.dataset.a); return; }
      var sw = e.target.closest('[data-bg]'); if (sw) { S.bg = sw.dataset.bg; commit(); return; }
      var m = e.target.closest('[data-l]');
      if (m) {
        var row = m.closest('.lx-row'), it = byId(row.dataset.id), k = m.dataset.l;
        if (k === 'lock') { it.lock = it.lock ? 0 : 1; commit(); }
        else if (k === 'vis') { it.vis = it.vis ? 0 : 1; if (!it.vis && sel === it.id) sel = null; commit(); }
        else if (k === 'up') reorder(it.id, idx(it.id) + 1);
        else if (k === 'dn') reorder(it.id, idx(it.id) - 1);
        return;
      }
      var r = e.target.closest('.lx-row'); if (r) { sel = r.dataset.id; refreshSel(); }
    }
    /* drag a layer row up or down to re-order (top of the list = in front) */
    var LD = null, noClick = false;
    function onLayerDown(e) {
      if (locked || e.button > 0 || e.target.closest('[data-l]')) return;
      var row = e.target.closest('.lx-row'); if (!row) return;
      if (e.pointerType === 'touch' && !e.target.closest('.lx-grip')) return;
      LD = { id: row.dataset.id, row: row, y: e.clientY, on: false, p: 0 };
      document.addEventListener('pointermove', onLayerMove); document.addEventListener('pointerup', onLayerUp); document.addEventListener('pointercancel', onLayerUp);
    }
    function layerSlot(y) {
      var rows = Array.prototype.slice.call(layersEl.querySelectorAll('.lx-row')), p = 0;
      rows.forEach(function (r) { var b = r.getBoundingClientRect(); if (y > b.top + b.height / 2) p++; });
      return { p: p, rows: rows };
    }
    function onLayerMove(e) {
      if (!LD) return;
      if (!LD.on) { if (Math.abs(e.clientY - LD.y) < 6) return; LD.on = true; LD.row.classList.add('dragging'); }
      e.preventDefault();
      var sl = layerSlot(e.clientY); LD.p = sl.p;
      sl.rows.forEach(function (r) { r.classList.remove('dropbefore', 'dropafter'); });
      if (sl.p < sl.rows.length) sl.rows[sl.p].classList.add('dropbefore'); else sl.rows[sl.rows.length - 1].classList.add('dropafter');
      var b = layersEl.getBoundingClientRect();
      if (e.clientY < b.top + 24) layersEl.scrollTop -= 12; else if (e.clientY > b.bottom - 24) layersEl.scrollTop += 12;
    }
    function onLayerUp() {
      document.removeEventListener('pointermove', onLayerMove); document.removeEventListener('pointerup', onLayerUp); document.removeEventListener('pointercancel', onLayerUp);
      var d = LD; LD = null; if (!d) return;
      if (!d.on) return;
      noClick = true; setTimeout(function () { noClick = false; }, 0);
      var D = S.items.slice().reverse(), from = -1, n;
      for (n = 0; n < D.length; n++) if (D[n].id === d.id) from = n;
      if (from < 0) { refreshSel(); return; }
      var it = D.splice(from, 1)[0], to = d.p - (d.p > from ? 1 : 0);
      if (to === from) { refreshSel(); return; }
      D.splice(to, 0, it); S.items = D.reverse(); sel = d.id; commit();
    }
    function refreshSel() { buildLayers(); buildBar(); drawSel(); }

    /* ---------- pointer work ---------- */
    function pt(e) { var r = cvEl.getBoundingClientRect(); return { x: (e.clientX - r.left) / scale, y: (e.clientY - r.top) / scale }; }
    function rot(v, a) { var c = Math.cos(a), s = Math.sin(a); return { x: v.x * c - v.y * s, y: v.x * s + v.y * c }; }
    function onDown(e) {
      if (locked || e.button > 0) return;
      var h = e.target.closest('[data-h]'), it, p = pt(e);
      if (h && sel) {
        it = byId(sel); if (!it || it.lock) return;
        var c = { x: it.x + it.w / 2, y: it.y + it.h / 2 };
        drag = { kind: h.dataset.h === 'rot' ? 'rot' : 'size', h: h.dataset.h, id: it.id, c: c, o: { x: it.x, y: it.y, w: it.w, h: it.h, r: it.r } };
        e.preventDefault(); return;
      }
      var t = e.target.closest('.lx-it');
      if (t) {
        it = byId(t.dataset.id); sel = it.id; refreshSel();
        if (!it.lock) drag = { kind: 'move', id: it.id, sx: p.x, sy: p.y, ox: it.x, oy: it.y };
        e.preventDefault(); return;
      }
      if (e.target.closest('.lx-sel')) return;
      sel = null; refreshSel();
    }
    function snapMove(it, nx, ny) {
      guides = [];
      var thr = 8 / scale, gx = null, gy = null;
      var xs = [0, CW / 2, CW], ys = [0, CH / 2, CH];
      S.items.forEach(function (o) { if (o === it || !o.vis || o.r % 360) return; xs.push(o.x, o.x + o.w / 2, o.x + o.w); ys.push(o.y, o.y + o.h / 2, o.y + o.h); });
      if (it.r % 360) return { x: nx, y: ny };
      var cand = [[nx, 0], [nx + it.w / 2, it.w / 2], [nx + it.w, it.w]], best = thr, dx = 0;
      cand.forEach(function (c) { xs.forEach(function (t) { var d = t - c[0]; if (Math.abs(d) < best) { best = Math.abs(d); dx = d; gx = t; } }); });
      var cy = [[ny, 0], [ny + it.h / 2, it.h / 2], [ny + it.h, it.h]], bestY = thr, dy = 0;
      cy.forEach(function (c) { ys.forEach(function (t) { var d = t - c[0]; if (Math.abs(d) < bestY) { bestY = Math.abs(d); dy = d; gy = t; } }); });
      if (gx != null) guides.push({ v: 1, at: gx });
      if (gy != null) guides.push({ v: 0, at: gy });
      return { x: nx + dx, y: ny + dy };
    }
    function drawGuides() {
      cvEl.querySelectorAll('.lx-g').forEach(function (n) { n.remove(); });
      guides.forEach(function (g) {
        var d = el('div', 'lx-g');
        if (g.v) d.style.cssText = 'left:' + g.at * scale + 'px;top:-14px;width:1px;height:' + (CH * scale + 28) + 'px';
        else d.style.cssText = 'top:' + g.at * scale + 'px;left:-14px;height:1px;width:' + (CW * scale + 28) + 'px';
        cvEl.appendChild(d);
      });
    }
    function onMove(e) {
      if (!drag || !ov) return;
      var it = byId(drag.id); if (!it) return; var p = pt(e);
      if (drag.kind === 'move') {
        var q = snapMove(it, drag.ox + (p.x - drag.sx), drag.oy + (p.y - drag.sy));
        it.x = q.x; it.y = q.y; drawGuides();
      } else if (drag.kind === 'rot') {
        var a = Math.atan2(p.y - drag.c.y, p.x - drag.c.x) * 180 / Math.PI + 90;
        a = ((a % 360) + 540) % 360 - 180;
        if (e.shiftKey) a = Math.round(a / 15) * 15; else { [0, 45, 90, 135, 180, -45, -90, -135, -180].forEach(function (s) { if (Math.abs(a - s) < 4) a = s; }); }
        it.r = rnd(a === -180 ? 180 : a);
      } else {
        var o = drag.o, th = o.r * Math.PI / 180, h = drag.h, sx = h.indexOf('e') >= 0 ? 1 : h.indexOf('w') >= 0 ? -1 : 0, sy = h.indexOf('s') >= 0 ? 1 : h.indexOf('n') >= 0 ? -1 : 0;
        var ax = -sx * o.w / 2, ay = -sy * o.h / 2;
        var aw = { x: drag.c.x + rot({ x: ax, y: ay }, th).x, y: drag.c.y + rot({ x: ax, y: ay }, th).y };
        var lp = rot({ x: p.x - drag.c.x, y: p.y - drag.c.y }, -th);
        var nw = o.w, nh = o.h;
        if (sx && sy) { var s = Math.max(Math.abs(lp.x - ax) / o.w, Math.abs(lp.y - ay) / o.h); nw = Math.max(12, o.w * s); nh = nw * o.h / o.w; }
        else if (sx) nw = Math.max(12, Math.abs(lp.x - ax));
        else nh = Math.max(12, Math.abs(lp.y - ay));
        var na = { x: -sx * nw / 2, y: -sy * nh / 2 }, ra = rot(na, th);
        var nc = { x: aw.x - ra.x, y: aw.y - ra.y };
        it.w = nw; it.h = nh; it.x = nc.x - nw / 2; it.y = nc.y - nh / 2;
      }
      place(it, idx(it.id)); placeSel(it);
    }
    function onUp() {
      if (!drag) return; drag = null; guides = [];
      if (cvEl) cvEl.querySelectorAll('.lx-g').forEach(function (n) { n.remove(); });
      commit();
    }
    function onKey(e) {
      if (!ov) return;
      var k = e.key, mod = e.ctrlKey || e.metaKey, i = sel && byId(sel);
      if (mod && (k === 'z' || k === 'Z')) { e.preventDefault(); e.stopPropagation(); e.shiftKey ? redo() : undo(); return; }
      if (mod && (k === 'y' || k === 'Y')) { e.preventDefault(); e.stopPropagation(); redo(); return; }
      if (mod) return;
      if (k === 'Escape') { e.preventDefault(); e.stopPropagation(); if (sel) { sel = null; refreshSel(); } else close(); return; }
      if (!i) return;
      var st = e.shiftKey ? 10 : 1, mv = null;
      if (k === 'ArrowLeft') mv = [-st, 0]; else if (k === 'ArrowRight') mv = [st, 0]; else if (k === 'ArrowUp') mv = [0, -st]; else if (k === 'ArrowDown') mv = [0, st];
      if (mv) { e.preventDefault(); e.stopPropagation(); if (!i.lock) { i.x += mv[0]; i.y += mv[1]; place(i, idx(i.id)); placeSel(i); clearTimeout(ov._nt); ov._nt = setTimeout(commit, 350); } return; }
      if (k === 'Delete' || k === 'Backspace') { e.preventDefault(); e.stopPropagation(); if (!i.lock) { i.vis = 0; sel = null; commit(); } return; }
      if (k === ']') { e.preventDefault(); reorder(i.id, idx(i.id) + 1); }
      if (k === '[') { e.preventDefault(); reorder(i.id, idx(i.id) - 1); }
    }
    goBtn.addEventListener('click', open);

    /* ---------- public bits the test engine uses ---------- */
    host._cv = {
      json: json, summary: summary, open: open, opened: false,
      lock: function () { locked = true; close(); goBtn.disabled = true; goBtn.textContent = 'Time is up'; host.classList.add('locked'); },
      reset: function () { reset(); }
    };
    initial(); commit(false); host.dataset.touched = '0';
    window.addEventListener('resize', paintPreview);
    setTimeout(paintPreview, 60);
    if (window.ResizeObserver) new ResizeObserver(function () { paintPreview(); }).observe(host.querySelector('.ct-cvprev'));
  }
  window.LayoutEditor = { mount: mount };
})();
