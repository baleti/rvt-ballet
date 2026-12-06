// Undo TREE (ui-199, replaces the linear stack). Every step is a node; doing something after an undo starts a new branch instead of dropping the old one (like Emacs undo-tree).
// Records view-state changes automatically (selection, hidden elements, categories / levels, isolate; NOT camera moves) and offers window.__undo.push({label, undo(), redo(), bytes?})
// so other features (edit commands) can put steps on the same tree. Ctrl+Z undo, Ctrl+Y / Ctrl+Shift+Z redo, command line U / UNDO / REDO / UNDO-TREE (modeless panel; click a step to jump to it).
// Memory is bounded: snapshots are compact (typed arrays of ids, hidden as sparse index lists, arrays shared between neighbouring steps when unchanged), and over MAX_NODES / MAX_BYTES
// the oldest side branches are dropped first, then the oldest trunk steps. The panel shows the current usage.
import './dockpanel.js';
const S = window.S, H = window.__winsel, $ = s => document.querySelector(s);
const MAX_NODES = 300, MAX_BYTES = 24 * 1024 * 1024;
let nextId = 1, root, current, cur = null, curSig = '', seenSig = '', seenAt = 0, restoring = false, mid = null;
const say = t => { const o = $('#cmdOut'); if (o) { o.textContent = t; o.style.color = ''; } };
const changed = () => window.dispatchEvent(new Event('undo-changed'));
const newRoot = () => ({id: 0, parent: null, kids: [], active: null, entry: null, label: 'initial state', t: Date.now(), seen: Date.now()});

// ---- compact snapshots
function hash(a) { let h = 2166136261; for (let i = 0; i < a.length; i++) h = Math.imul(h ^ a[i], 16777619); return h >>> 0; }
const same = (a, b) => { if (a === b) return true; if (!a || !b || a.length !== b.length) return false; for (let i = 0; i < a.length; i++) if (a[i] !== b[i]) return false; return true; };
function snap() {
  const hid = []; for (let i = 0; i < S.hidden.length; i++) if (S.hidden[i]) hid.push(i);
  const s = {n: S.hidden.length, sel: Uint32Array.from(S.sel), hid: Uint32Array.from(hid), cat: [...S.catHidden], lvl: [...S.lvlHidden], iso: S.isolate ? Uint32Array.from(S.isolate) : null, ghost: S.isoGhost};
  if (cur) { for (const k of ['sel', 'hid', 'iso']) if (same(s[k], cur[k])) s[k] = cur[k]; }        // share unchanged arrays with the previous snapshot: no extra memory
  return s;
}
const sig = s => [s.sel.length, hash(s.sel), s.hid.length, hash(s.hid), s.cat.join('|'), s.lvl.join('|'), s.iso ? s.iso.length + ':' + hash(s.iso) : '-'].join(';');
function label(a, b) {
  if (!a.iso && b.iso) return 'isolate ' + b.iso.length; if (a.iso && !b.iso) return 'end isolate';
  if (a.hid.length !== b.hid.length || !same(a.hid, b.hid)) return b.hid.length > a.hid.length ? 'hide ' + (b.hid.length - a.hid.length) : 'unhide ' + (a.hid.length - b.hid.length);
  if (a.cat.join() !== b.cat.join() || a.lvl.join() !== b.lvl.join()) return 'visibility';
  return 'select ' + b.sel.length;
}
function apply(s) {
  restoring = true;
  if (S.hidden.length === s.n) { S.hidden.fill(0); for (const i of s.hid) S.hidden[i] = 1; }
  S.catHidden = new Set(s.cat); S.lvlHidden = new Set(s.lvl); S.isolate = s.iso ? new Set(s.iso) : null; S.isoGhost = s.ghost;
  const bi = $('#bIsolate'); if (bi) bi.classList.toggle('on', !!s.iso);
  H.setSelection([...s.sel]);
  const tab = document.querySelector('#tabs button.on'); if (tab) tab.click();       // re-render the browser tab so its checkboxes match
  cur = snap(); curSig = seenSig = sig(cur); restoring = false;
}

// ---- tree
function attach(entry, label) {
  const n = {id: nextId++, parent: current, kids: [], active: null, entry, label: label || entry.label || 'step', t: Date.now(), seen: Date.now()};
  current.kids.push(n); current.active = n; current = n; prune(); changed(); return n;
}
function arrays(n, set) { const e = n.entry; if (!e) return; for (const s of e.snaps || []) for (const k of ['sel', 'hid', 'iso']) if (s[k]) set.add(s[k]); }
function bytes() { const set = new Set(); let extra = 0, count = 0; (function walk(n) { count++; arrays(n, set); if (n.entry && n.entry.bytes) extra += n.entry.bytes; n.kids.forEach(walk); })(root); let b = extra; set.forEach(a => b += a.byteLength); return {nodes: count - 1, bytes: b}; }
function onPath() { const p = new Set(); for (let n = current; n; n = n.parent) p.add(n); for (let n = current; n; n = n.active) p.add(n); return p; }
function detach(n) { n.parent.kids = n.parent.kids.filter(k => k !== n); if (n.parent.active === n) n.parent.active = n.parent.kids[n.parent.kids.length - 1] || null; }
function prune() {
  for (let guard = 0; guard < 1000; guard++) {
    const u = bytes(); if (u.nodes <= MAX_NODES && u.bytes <= MAX_BYTES) return;
    const keep = onPath(), leaves = []; (function walk(n) { if (!n.kids.length && !keep.has(n)) leaves.push(n); n.kids.forEach(walk); })(root);
    if (leaves.length) { leaves.sort((a, b) => a.seen - b.seen); detach(leaves[0]); continue; }       // oldest unvisited side branch first
    if (current === root || !root.kids.length) return;
    const next = root.kids.find(k => keep.has(k)) || root.kids[0]; next.parent = null; next.entry = null; next.label = 'older history dropped'; root = next;     // then the oldest trunk step
  }
}
function commitPending() {       // a change that has not settled yet is recorded now (so Ctrl+Z right after a click works)
  if (restoring || !S.meta || !cur) return; const now = snap(), s = sig(now); if (s === curSig) return;
  const before = cur; attach({undo: () => apply(before), redo: () => apply(now), snaps: [before, now]}, label(before, now)); cur = now; curSig = seenSig = s;
}
function stepUndo() { const n = current; if (!n.parent) return null; n.entry.undo(); current = n.parent; current.active = n; current.seen = Date.now(); return n; }
function stepRedo() { const n = current.active || current.kids[current.kids.length - 1]; if (!n) return null; n.entry.redo(); current = n; n.seen = Date.now(); return n; }
function path(n) { const p = []; for (; n; n = n.parent) p.unshift(n); return p; }
const U = window.__undo = {
  push(e) { if (!e || typeof e.undo !== 'function' || typeof e.redo !== 'function') return; commitPending(); attach(e); if (S.meta) { cur = snap(); curSig = seenSig = sig(cur); } },
  undo() { commitPending(); const n = stepUndo(); if (!n) { say('nothing to undo'); return false; } changed(); say('undo: ' + n.label + '  (' + U.depth.undo + ' left)'); return true; },
  redo() { commitPending(); const n = stepRedo(); if (!n) { say('nothing to redo'); return false; } changed(); say('redo: ' + n.label); return true; },
  goto(id) {       // jump to any node: undo up to the common ancestor, then redo down to the target
    commitPending(); let target = null; (function walk(n) { if (n.id === id) target = n; n.kids.forEach(walk); })(root); if (!target || target === current) return false;
    const want = path(target), have = new Set(path(current)); let lca = target; while (!have.has(lca)) lca = lca.parent;
    while (current !== lca) stepUndo();
    for (const n of want.slice(want.indexOf(lca) + 1)) { current.active = n; stepRedo(); }
    changed(); say('now at: ' + current.label); return true;
  },
  get depth() { let u = 0, r = 0; for (let n = current; n.parent; n = n.parent) u++; for (let n = current.active; n; n = n.active) r++; return {undo: u, redo: r}; },
  get root() { return root; }, get current() { return current; }, usage: bytes,
  clear() { root = current = newRoot(); cur = S.meta ? snap() : null; curSig = cur ? sig(cur) : ''; seenSig = curSig; changed(); },
};
root = current = newRoot();
setInterval(() => {
  if (restoring || !S.meta) return;
  if (S.mid !== mid) { mid = S.mid; U.clear(); return; }
  if (!cur) { cur = snap(); curSig = seenSig = sig(cur); return; }
  const s = sig(snap()); if (s !== seenSig) { seenSig = s; seenAt = performance.now(); return; }
  if (s !== curSig && performance.now() - seenAt >= 200) commitPending();
}, 250);
addEventListener('keydown', e => {
  if (!(e.ctrlKey || e.metaKey) || e.altKey || /INPUT|SELECT|TEXTAREA/.test(e.target.tagName) && e.target.value) return;
  const k = e.key.toLowerCase();
  if (k === 'u' && e.shiftKey) { e.preventDefault(); e.stopImmediatePropagation(); togglePanel(); }
  else if (k === 'z' && !e.shiftKey) { e.preventDefault(); e.stopImmediatePropagation(); U.undo(); }
  else if (k === 'y' || (k === 'z' && e.shiftKey)) { e.preventDefault(); e.stopImmediatePropagation(); U.redo(); }
}, true);

// ---- modeless dock panel: UNDO-TREE (dockpanel.js: tabs / tiles / columns / own window)
const esc = s => String(s).replace(/[&<>]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;'}[c]));
function rows() {
  const out = [], trunk = onPath();
  (function emit(n, pre) {
    out.push({n, pre}); const kids = n.kids.slice().sort((a, b) => (a === n.active) - (b === n.active));      // the active child last: it continues the trunk
    kids.slice(0, -1).forEach(k => emit(k, pre + '│ ')); if (kids.length) emit(kids[kids.length - 1], pre);
  })(root, '');
  return out.map(r => Object.assign(r, {on: trunk.has(r.n)}));
}
const fmt = b => b > 1048576 ? (b / 1048576).toFixed(1) + ' MB' : Math.max(1, Math.round(b / 1024)) + ' KB';
function render() {
  const p = panelEl; if (!p) return; const u = bytes(), body = p.querySelector('.utbody');
  body.innerHTML = rows().map(r => `<div class="utrow${r.n === current ? ' cur' : ''}${r.on ? ' on' : ''}" data-id="${r.n.id}"><span class="utpre">${esc(r.pre)}</span><span class="utdot">${r.n === current ? '●' : '○'}</span> ${esc(r.n.label)}<span class="dim"> ${new Date(r.n.t).toTimeString().slice(0, 8)}</span></div>`).join('');
  p.querySelector('.utinfo').textContent = u.nodes + ' steps, ' + fmt(u.bytes) + ' (limit ' + MAX_NODES + ' steps / ' + fmt(MAX_BYTES) + '; oldest side branches go first)';
  const cu = body.querySelector('.cur'); if (cu) cu.scrollIntoView({block: 'nearest'});
}
let panelEl = null;
function togglePanel(force) {
  const D = window.__dock; if (!D) return;
  if (D.has('undotree')) { if (force !== true) D.close('undotree'); return; }
  const p = document.createElement('div'); p.id = 'undotree'; p.innerHTML = '<div class="utbody"></div><div class="utinfo dim"></div>';
  const tools = document.createElement('span'); tools.className = 'uttools'; tools.innerHTML = '<button class="utu" title="Undo (Ctrl+Z)">undo</button><button class="utr" title="Redo (Ctrl+Y)">redo</button>';
  tools.querySelector('.utu').onclick = () => U.undo(); tools.querySelector('.utr').onclick = () => U.redo();
  p.querySelector('.utbody').onclick = e => { const r = e.target.closest('.utrow'); if (r) U.goto(+r.dataset.id); };
  panelEl = p; D.open({id: 'undotree', title: 'Undo tree', el: p, tools, col: 'side', defH: 240, onClose: () => { panelEl = null; }}); render();
}
window.addEventListener('undo-changed', render);
window.__undoTree = togglePanel;
