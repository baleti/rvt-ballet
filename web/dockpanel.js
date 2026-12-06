// Native dock manager. Owns the two side columns (#side = left, #left = right). Every panel (Properties, Project Browser, undo tree, DataGrids) is a registered panel with a title, a content element and a dock state:
//   'dock'  tiled in a column: several panels can share a tile as tabs, tiles are split vertically with resizable splitters, tabs drag between tiles / columns (drop target highlight + insertion bar)
//   'pop'   its own native OS window (window.open popup, an ordinary toplevel of the browser; title "rvt-ballet - <Panel>"). The element is adopted into the popup document, so every handler keeps running in the
//           main window: selection, edits and window.__undo.push stay single-tree, no message passing needed. Closing the popup (or its Dock button / Alt+D) re-docks the panel.
//   'float' in-page floating window: fallback when a popup is blocked or no column exists
// API (window.__dock): open({id,title,el,tools,closable,onClose,grp,col,defH}), close(id), has(id), activate(id), popout(id), dock(id), panels, state(id), layout (JSON), setTitle(id,t).
// Layout (panel -> tile/column, tile heights, column widths) is remembered in localStorage 'rb.dock.v1'.
const $ = s => document.querySelector(s), LSK = 'rb.dock.v1', CN = ['side', 'left'], MINH = 60;
let saved = {}; try { saved = JSON.parse(localStorage.getItem(LSK) || '{}') || {}; } catch (_) {}
const panels = new Map(), cols = {side: [], left: []}; let uid = 0, ready = false, fz = 8;
const colEl = c => document.getElementById(c), colsOk = () => CN.filter(c => colEl(c));
const changed = () => { requestAnimationFrame(() => window.dispatchEvent(new Event('resize'))); window.dispatchEvent(new Event('dock-changed')); };
const say = t => { const o = $('#cmdOut'); if (o) { o.textContent = t; o.style.color = ''; } };
function layoutJson() { return {cols: Object.fromEntries(CN.map(c => [c, cols[c].map(t => ({p: t.panels.slice(), a: t.active, h: t.h || null}))])), w: Object.fromEntries(CN.map(c => [c, colEl(c) && colEl(c).style.width ? parseInt(colEl(c).style.width) : (saved.w || {})[c] || null])), popped: [...panels.values()].filter(p => p.state === 'pop').map(p => p.id)}; }
function persist() { if (!ready) return; try { localStorage.setItem(LSK, JSON.stringify(layoutJson())); } catch (_) {} }
function savedLoc(id, ok) { for (const c of ok) { const pl = (saved.cols || {})[c] || []; for (let ti = 0; ti < pl.length; ti++) if ((pl[ti].p || []).includes(id)) return {c, tk: c + ti, ti, h: pl[ti].h, a: pl[ti].a}; } return null; }
const tkOrder = t => t.tk == null ? 1e9 : +String(t.tk).replace(/\D/g, '');

// ---- tiles
function mkTile(c, tk, h) {
  const t = {id: ++uid, c, tk, h: h || null, panels: [], active: null}, d = document.createElement('div'); d.className = 'dk-tile';
  d.innerHTML = '<div class="dk-head"></div><div class="dk-body"></div>'; t.dom = d; t.head = d.firstChild; t.body = d.lastChild; return t;
}
function newTile(c, p, index, h, tk) { const t = mkTile(c, tk, h); const ts = cols[c]; ts.splice(Math.max(0, Math.min(index == null ? ts.length : index, ts.length)), 0, t); addTab(t, p); return t; }
function addTab(t, p) { t.panels.push(p.id); t.active = p.id; p.tile = t; p.state = 'dock'; }
function leave(p) {          // take p out of whatever holds it (tile, float shell, popup)
  const t = p.tile;
  if (t) { t.panels = t.panels.filter(i => i !== p.id); if (t.active === p.id) t.active = t.panels[t.panels.length - 1] || null; p.lastCol = t.c; p.lastH = t.h; if (!t.panels.length) { const ts = cols[t.c]; ts.splice(ts.indexOf(t), 1); t.dom.remove(); t.split && t.split.remove(); } p.tile = null; }
  if (p.fl) { p.fl.remove(); p.fl = null; }
  if (p.state === 'pop' && p.win) { clearInterval(p.poll); const w = p.win; p.win = null; p.state = 'dock'; try { if (p.el.ownerDocument !== document) document.adoptNode(p.el); } catch (_) {} try { w.close(); } catch (_) {} }
}
function mkSplit(c, t) {
  const s = document.createElement('div'); s.className = 'dk-split'; s.title = 'Drag to resize';
  s.onpointerdown = e => {
    const ts = cols[c], i = ts.indexOf(t), A = ts[i - 1]; if (!A) return; const y0 = e.clientY, h0 = A.dom.getBoundingClientRect().height, colH = colEl(c).clientHeight; s.setPointerCapture(e.pointerId); e.preventDefault();
    s.onpointermove = ev => { A.h = Math.round(Math.max(MINH, Math.min(colH - MINH * (ts.length - i), h0 + ev.clientY - y0))); flex(c); };
    s.onpointerup = () => { s.onpointermove = s.onpointerup = null; persist(); changed(); };
  }; return s;
}
const flex = c => cols[c].forEach((t, i, a) => { t.dom.style.flex = (i < a.length - 1 && t.h) ? `0 0 ${t.h}px` : '1 1 0'; });
function mkResizer(c) {
  const r = document.createElement('div'); r.className = 'dk-colrz dk-colrz-' + c; r.title = 'Drag to resize the column';
  r.onpointerdown = e => { const el = colEl(c), w0 = el.getBoundingClientRect().width, x0 = e.clientX; r.setPointerCapture(e.pointerId); e.preventDefault();
    r.onpointermove = ev => { const w = Math.round(Math.max(200, Math.min(innerWidth * .7, w0 + (c === 'side' ? 1 : -1) * (ev.clientX - x0)))); el.style.width = w + 'px'; el.style.flex = 'none'; };
    r.onpointerup = () => { r.onpointermove = r.onpointerup = null; persist(); changed(); }; };
  return r;
}
function layout() {
  for (const c of colsOk()) {
    const el = colEl(c), ts = cols[c], want = []; if (!el.__rz) el.__rz = mkResizer(c);
    ts.forEach((t, i) => { if (i) want.push(t.split || (t.split = mkSplit(c, t))); want.push(t.dom); }); want.push(el.__rz);
    for (const n of [...el.children]) if (!want.includes(n) && /(^| )dk-/.test(n.className || '')) n.remove();
    want.forEach((n, i) => { if (el.children[i] !== n) el.insertBefore(n, el.children[i] || null); });
    flex(c); ts.forEach(renderTile);
    if (saved.w && saved.w[c] && !el.dataset.dkw) { el.style.width = saved.w[c] + 'px'; el.style.flex = 'none'; el.dataset.dkw = 1; }
  }
  changed();
}
function renderTile(t) {
  const h = t.head; h.textContent = '';
  for (const id of t.panels) {
    const p = panels.get(id), tab = document.createElement('span'); tab.className = 'dk-tab' + (id === t.active ? ' on' : ''); tab.dataset.id = id; tab.title = p.title + '  (drag to move, double-click to pop out)';
    const lab = document.createElement('span'); lab.className = 'dk-tl'; lab.textContent = p.title; tab.appendChild(lab);
    if (p.closable) { const x = document.createElement('i'); x.className = 'x'; x.textContent = '×'; x.title = 'Close'; x.onclick = e => { e.stopPropagation(); close(id); }; tab.appendChild(x); }
    tab.onpointerdown = e => tabDown(e, p); tab.ondblclick = e => { if (!e.target.classList.contains('x')) popout(id); }; h.appendChild(tab);
  }
  const sp = document.createElement('span'); sp.className = 'sp'; h.appendChild(sp);
  const ap = panels.get(t.active); if (ap && ap.tools) h.appendChild(ap.tools);
  const b = document.createElement('button'); b.className = 'dk-pop'; b.textContent = '⧉'; b.title = 'Pop out into its own window'; b.onclick = () => t.active && popout(t.active); h.appendChild(b);
  for (const id of t.panels) { const p = panels.get(id); if (p.el.parentNode !== t.body) t.body.appendChild(p.el); p.el.classList.toggle('dk-off', id !== t.active); }
}
function activate(p) { if (p.tile) { p.tile.active = p.id; renderTile(p.tile); persist(); } }

// ---- drag (tabs, floating heads)
let ghost = null, ins = null;
function hit(x, y) {
  for (const c of colsOk()) {
    const el = colEl(c), r = el.getBoundingClientRect(); if (x < r.left || x > r.right || y < r.top || y > r.bottom) continue;
    const ts = cols[c];
    for (let i = 0; i < ts.length; i++) { const b = ts[i].dom.getBoundingClientRect(); if (y < b.top || y > b.bottom) continue; const rel = (y - b.top) / b.height;
      if (y - b.top < 26 || (rel > .25 && rel < .75)) return {c, mode: 'tab', tile: ts[i]}; return {c, mode: rel <= .25 ? 'before' : 'after', tile: ts[i]}; }
    return {c, mode: 'end'};
  }
  return null;
}
function showTarget(t, x, y) {
  CN.forEach(c => colEl(c) && colEl(c).classList.toggle('dock-target', !!t && t.c === c));
  for (const c of CN) cols[c].forEach(k => k.dom.classList.toggle('dock-tab', !!t && t.tile === k && t.mode === 'tab'));
  const v = $('#view'); if (v) v.classList.toggle('dock-pop', !t);
  if (!ins) { ins = document.createElement('div'); ins.className = 'dk-ins'; document.body.appendChild(ins); }
  if (t && t.mode !== 'tab') { const r = t.mode === 'end' ? colEl(t.c).getBoundingClientRect() : t.tile.dom.getBoundingClientRect(), yy = t.mode === 'before' ? r.top : t.mode === 'after' ? r.bottom : (cols[t.c].length ? r.bottom - 2 : r.top + 2); ins.style.cssText = `display:block;left:${r.left}px;width:${r.width}px;top:${yy - 2}px`; } else ins.style.display = 'none';
}
function endDrag() { showTarget(undefined); if (ins) ins.style.display = 'none'; const v = $('#view'); if (v) v.classList.remove('dock-pop'); CN.forEach(c => colEl(c) && colEl(c).classList.remove('dock-target')); if (ghost) { ghost.remove(); ghost = null; } }
function tabDown(e, p) {
  if (e.button !== 0 || e.target.classList.contains('x')) return; const sx = e.clientX, sy = e.clientY, el = e.currentTarget; let on = false; try { el.setPointerCapture(e.pointerId); } catch (_) {}
  const mv = ev => { if (!on && Math.hypot(ev.clientX - sx, ev.clientY - sy) > 5) { on = true; ghost = document.createElement('div'); ghost.className = 'dk-ghost'; ghost.textContent = p.title; document.body.appendChild(ghost); }
    if (on) { ghost.style.left = ev.clientX + 8 + 'px'; ghost.style.top = ev.clientY + 8 + 'px'; showTarget(hit(ev.clientX, ev.clientY)); } };
  const up = ev => { el.removeEventListener('pointermove', mv); el.removeEventListener('pointerup', up); el.removeEventListener('pointercancel', up); try { el.releasePointerCapture(ev.pointerId); } catch (_) {}
    const t = on ? hit(ev.clientX, ev.clientY) : null; endDrag();
    if (!on) { if (p.tile) activate(p); return; }
    if (t) dockTo(p, t); else popout(p.id, ev); };
  el.addEventListener('pointermove', mv); el.addEventListener('pointerup', up); el.addEventListener('pointercancel', up);
}
function dockTo(p, t) {
  if (t.mode === 'tab' && t.tile === p.tile) return activate(p);
  if (p.tile && p.tile.panels.length === 1 && t.tile === p.tile) return;
  const anchor = t.tile, was = p.tile; leave(p);
  if (t.mode === 'tab') addTab(anchor, p); else { const ts = cols[t.c]; let i = t.mode === 'end' ? ts.length : ts.indexOf(anchor) + (t.mode === 'after' ? 1 : 0); newTile(t.c, p, i, p.lastH || p.defH, null); }
  layout(); persist();
}

// ---- floating fallback
function floatIt(p, why) {
  leave(p); p.state = 'float'; const f = document.createElement('div'); f.className = 'dk-float'; f.style.cssText = `left:${p.fx ?? 120}px;top:${p.fy ?? 90}px;z-index:${++fz + 6}`;
  f.innerHTML = '<div class="dk-fhead"><b></b><span class="sp"></span><button class="dk-dockb" title="Dock back into a column">Dock</button><button class="dk-fx">×</button></div><div class="dk-fbody"></div>';
  f.querySelector('b').textContent = p.title; f.querySelector('.dk-fbody').appendChild(p.el); p.el.classList.remove('dk-off'); document.body.appendChild(f); p.fl = f;
  f.querySelector('.dk-fx').onclick = () => close(p.id); f.querySelector('.dk-dockb').onclick = () => { if (colsOk().length) { leave(p); place(p, {col: p.lastCol, force: true}); } };
  f.onpointerdown = () => { f.style.zIndex = ++fz + 6; };
  const hd = f.querySelector('.dk-fhead'); hd.onpointerdown = e => { if (e.target.tagName === 'BUTTON') return; const b = f.getBoundingClientRect(), dx = e.clientX - b.left, dy = e.clientY - b.top; hd.setPointerCapture(e.pointerId);
    hd.onpointermove = ev => { f.style.left = (p.fx = ev.clientX - dx) + 'px'; f.style.top = (p.fy = ev.clientY - dy) + 'px'; showTarget(hit(ev.clientX, ev.clientY)); };
    hd.onpointerup = ev => { hd.onpointermove = hd.onpointerup = null; const t = hit(ev.clientX, ev.clientY); endDrag(); if (t) { f.remove(); p.fl = null; dockTo(Object.assign(p, {tile: null, state: 'dock'}), t); } }; };
  layout(); persist(); if (why) say('popup blocked: "' + p.title + '" floats inside the page instead (Dock button re-docks it)');
}

// ---- native OS window (popup)
function popout(id, ev) {
  const p = panels.get(id); if (!p || p.state === 'pop') return false;
  const w = window.open('/panel.html?panel=' + encodeURIComponent(id), 'rvtballet-panel-' + id.replace(/\W+/g, '-'), 'popup,width=' + (p.pw || 900) + ',height=' + (p.ph || 600));
  if (!w) { if (p.state !== 'float') floatIt(p, true); return false; }
  p.lastCol = p.tile ? p.tile.c : p.lastCol; leave(p); p.state = 'pop'; p.win = w; p.attached = false; layout(); persist();
  p.poll = setInterval(() => { if (p.win && p.win.closed) redock(id); else if (!p.attached && Date.now() - p.t0 > 6000) { try { p.win.close(); } catch (_) {} redock(id, true); } }, 400); p.t0 = Date.now(); return true;
}
function attach(id, w) {          // called by /panel.html in the popup
  const p = panels.get(id); if (!p || p.state !== 'pop') { try { w.close(); } catch (_) {} return false; }
  const doc = w.document; doc.title = 'rvt-ballet - ' + p.title; p.win = w;
  for (const l of document.querySelectorAll('link[rel=stylesheet]')) doc.head.appendChild(l.cloneNode());
  doc.documentElement.className = document.documentElement.className; doc.body.className = document.body.className;
  doc.body.innerHTML = '<div class="dk-popwin"><div class="dk-popbar"><b></b><span class="sp"></span><button class="dk-dockb" title="Dock this panel back into the main window (Alt+D)">Dock</button></div><div class="dk-popbody"></div></div>';
  doc.querySelector('.dk-popbar b').textContent = p.title; doc.querySelector('.dk-dockb').onclick = () => dock(id);
  p.el.classList.remove('dk-off'); doc.querySelector('.dk-popbody').appendChild(doc.adoptNode(p.el)); p.attached = true;
  w.addEventListener('pagehide', () => redock(id)); w.addEventListener('keydown', e => { if (e.altKey && (e.key === 'd' || e.key === 'D')) { e.preventDefault(); dock(id); } });
  persist(); return true;
}
function redock(id, failed) {
  const p = panels.get(id); if (!p || p.state !== 'pop') return; clearInterval(p.poll); const w = p.win; p.win = null; p.state = 'dock';
  try { if (p.el.ownerDocument !== document) document.adoptNode(p.el); } catch (_) {}
  try { if (w && !w.closed) w.close(); } catch (_) {}
  place(p, {col: p.lastCol, force: true}); if (failed) say('the panel window did not start: "' + p.title + '" docked again');
}
const dock = id => { const p = panels.get(id); if (!p) return; if (p.state === 'pop') redock(id); else if (p.state === 'float') { leave(p); place(p, {col: p.lastCol, force: true}); } };
addEventListener('pagehide', () => { for (const p of panels.values()) if (p.state === 'pop' && p.win) try { p.win.close(); } catch (_) {} });

// ---- public
const roomiest = ok => ok.slice().sort((a, b) => (colEl(b).clientHeight / (cols[b].length + 1)) - (colEl(a).clientHeight / (cols[a].length + 1)) || (a === 'left' ? -1 : 1))[0];
function place(p, o) {
  const ok = colsOk(); if (!ok.length) return floatIt(p);
  const loc = o.force ? null : savedLoc(p.id, ok); let tile = null, c = o.col && ok.includes(o.col) ? o.col : null;
  if (loc) { c = loc.c; tile = cols[c].find(t => t.tk === loc.tk) || null; }
  if (!loc && !c && p.grp) { const last = [...panels.values()].reverse().find(q => q !== p && q.grp === p.grp && q.tile); if (last) tile = last.tile; }
  if (tile) { addTab(tile, p); if (loc && loc.a && loc.a !== p.id && tile.panels.includes(loc.a)) tile.active = loc.a; }
  else { c = c || roomiest(ok); let idx = cols[c].length; if (loc) { idx = cols[c].findIndex(t => tkOrder(t) > loc.ti); if (idx < 0) idx = cols[c].length; } newTile(c, p, idx, loc ? loc.h : (p.lastH || p.defH), loc ? loc.tk : null); }
  layout(); persist();
}
function open(o) {
  let p = panels.get(o.id); if (p) { if (p.state === 'dock') activate(p); else if (p.state === 'pop') try { p.win.focus(); } catch (_) {} return p; }
  p = {id: o.id, title: o.title || o.id, el: o.el, tools: o.tools, closable: o.closable !== false, onClose: o.onClose, grp: o.grp, defH: o.defH, state: 'dock'}; panels.set(o.id, p);
  place(p, o); if (ready && (saved.popped || []).includes(o.id)) offerRestore(p); return p;
}
function close(id) {
  const p = panels.get(id); if (!p || p.closing) return; p.closing = true; try { p.onClose && p.onClose(); } catch (e) { console.error(e); }
  clearInterval(p.poll); leave(p); try { if (p.el.ownerDocument !== document) document.adoptNode(p.el); } catch (_) {} p.el.remove(); panels.delete(id); layout(); persist();
}
function setTitle(id, t) { const p = panels.get(id); if (!p) return; p.title = t; if (p.tile) renderTile(p.tile); if (p.win && p.win.document) p.win.document.title = 'rvt-ballet - ' + t; }
function offerRestore(p) {
  const b = document.createElement('div'); b.className = 'dk-toast'; b.innerHTML = '<span></span> <button class="y">Pop out again</button> <button class="n">x</button>'; b.firstChild.textContent = '"' + p.title + '" was in its own window last time.';
  b.querySelector('.y').onclick = () => { popout(p.id); b.remove(); }; b.querySelector('.n').onclick = () => b.remove(); document.body.appendChild(b); setTimeout(() => b.remove(), 20000);
}
function wrapBuiltins() {
  const r = document.getElementById('right'), l = document.getElementById('left'); if (!r || !l || !document.getElementById('side')) return;
  const pb = document.createElement('div'); pb.id = 'pbpanel'; while (l.firstChild) pb.appendChild(l.firstChild); l.appendChild(pb);
  open({id: 'properties', title: 'Properties', el: r, closable: false, col: 'side'}); open({id: 'browser', title: 'Project Browser', el: pb, closable: false, col: 'left'});
}
window.__dock = {open, close, has: id => panels.has(id), activate: id => { const p = panels.get(id); p && (p.state === 'dock' ? activate(p) : null); }, popout: id => popout(id), dock, attach, setTitle, state: id => (panels.get(id) || {}).state, panels, cols, get layout() { return layoutJson(); }, tileOf: id => (panels.get(id) || {}).tile, floatIt: id => panels.has(id) && floatIt(panels.get(id))};
if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', () => { wrapBuiltins(); ready = true; }); else { wrapBuiltins(); ready = true; }
