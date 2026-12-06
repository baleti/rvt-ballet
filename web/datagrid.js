// Reusable DataGrid + filter box (revit-ballet DataGrid port). MODELESS dock panel (dockpanel.js): tabbed/tiled in a side column, drag to move, pop out to a native window; never blocks the viewer, canvas or command line.
//   import {openGrid} from '/datagrid.js';
//   openGrid({title, columns: ['Name','Level'] | [{key,label,edit}], rows: [{Name:..}], multi: true, query: '', actions: [{label, run(rows, idxs)}], onRun(rows, idxs), closeOnRun: false,
//             live(rows) (called as the row selection changes: select them in the viewer), rowIx(row) -> viewer element indices (viewer selection highlights rows), onEdit(row,key,value,old), focus: false})
// Editable columns: columns[i].edit = {type: 'text'|'number', options?: [..] (select), when?(row) -> bool, commit(row, value, oldValue) -> Promise}; double-click or F2 edits, Enter commits, Esc cancels, Tab commits and moves on.
// Every committed edit is pushed onto the undo tree (window.__undo.push) with an inverse. Without a backend the column simply has no `edit` and stays read-only.
// Keys: type = filter (query DSL, see filterquery.js), Up/Down/PgUp/PgDn/Home/End move, Space toggles, Shift+arrows extends, Ctrl+A all, Enter runs, Esc closes (only while the focus is inside the panel).
// Header: click sorts (shift-click adds a key is not needed: use /s in the query), drag reorders, right-click hides. Rows are virtualised (fixed height).
import { parse, apply, schemaFor, compareValues } from './filterquery.js';
import './dockpanel.js';
const RH = 22, OVER = 8;
const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));
export function openGrid(o) {
  const pid = 'grid:' + (o.title || 'grid'); window.__dock && window.__dock.has(pid) && window.__dock.close(pid);
  const cols = (o.columns || Object.keys(o.rows[0] || {})).map(c => typeof c === 'string' ? {key: c, label: c} : c);
  const schema = schemaFor(cols.map(c => c.key)); if (o.haystackKeys) schema.haystack = r => o.haystackKeys.map(k => r[k]).filter(v => v != null).join(' ');
  const labels = Object.fromEntries(cols.map(c => [c.key, c.label ?? c.key]));
  const st = {rows: o.rows, vis: [], order: cols.map(c => c.key), hidden: new Set(o.hiddenColumns || []), sortKey: null, sortDesc: false, sel: new Set(), cur: 0, anchor: 0, shownCols: [], query: o.query || ''};
  const d = document.createElement('div'); d.className = 'dgpanel'; d.tabIndex = -1; const colDef = Object.fromEntries(cols.map(c => [c.key, c]));
  d.innerHTML = `<div class="dghead"><b>${esc(o.title || 'Select')}</b><span class="dim dgcount"></span></div>
    <input class="dgq" placeholder="filter (e.g. single //level 2 /s count)" spellcheck="false" autocomplete="off">
    <div class="dgcols"></div><div class="dgscroll" tabindex="-1"><div class="dgspacer"><div class="dgrows"></div></div></div>
    <div class="dgfoot"><span class="dim dgstat"></span><span class="dgacts"></span><button class="dgrun">Run (Enter)</button></div>`;
  const $ = s => d.querySelector(s), W = () => d.ownerDocument.defaultView || window, q = $('.dgq'), sc = $('.dgscroll'), sp = $('.dgspacer'), rowsEl = $('.dgrows'), head = $('.dgcols');
  const LK = 'rb.dg.' + (o.title || 'grid'); let saved = {}; try { saved = JSON.parse(localStorage.getItem(LK) || '{}'); } catch (e) {}
  const persist = () => { try { localStorage.setItem(LK, JSON.stringify({widths, order: st.order, hidden: [...st.hidden]})); } catch (e) {} };
  const widths = {...(saved.widths || {})}; const colW = k => widths[k] ?? (cols.find(c => c.key === k)?.width || 150);
  q.value = st.query; if (saved.order) st.order = saved.order.filter(k => cols.some(c => c.key === k)).concat(cols.map(c => c.key).filter(k => !saved.order.includes(k))); if (saved.hidden && !o.hiddenColumns) saved.hidden.forEach(k => st.hidden.add(k));
  function recompute() {
    const t0 = performance.now(), r = apply(st.rows, schema, parse(st.query));
    let idx = r.rowIndices.slice();
    if (st.sortKey && !r.ordersRows) { const key = st.sortKey, dsc = st.sortDesc; const cell = i => schema.cellText(st.rows[i], key); idx.sort((a, b) => compareValues(cell(a), cell(b), dsc) || a - b); }
    st.vis = idx;
    const base = st.order.filter(k => !st.hidden.has(k)); // user order / hidden set, the query's /ft /at /rt apply on top
    const q2 = r.columns; const queryChangesCols = parse(st.query).columnOps.length || r.filterFields.length;
    st.shownCols = queryChangesCols ? st.order.filter(k => q2.includes(k)) : base;
    st.cur = Math.min(st.cur, Math.max(0, idx.length - 1));
    $('.dgcount').textContent = `${idx.length} / ${st.rows.length}`; st.ms = performance.now() - t0;
    renderHead(); sp.style.height = idx.length * RH + 'px'; sp.style.width = st.shownCols.reduce((a, k) => a + colW(k), 0) + 'px'; render(true); status();
  }
  function renderHead() {
    head.innerHTML = st.shownCols.map(k => `<div class="dgh" draggable="true" data-k="${esc(k)}" style="width:${colW(k)}px">${esc(labels[k])}${st.sortKey === k ? (st.sortDesc ? ' ▼' : ' ▲') : ''}<i class="dgrz" data-k="${esc(k)}"></i></div>`).join('');
  }
  let lastFirst = -1, lastLast = -1;
  function render(force) {
    const first = Math.max(0, Math.floor(sc.scrollTop / RH) - OVER), last = Math.min(st.vis.length, Math.ceil((sc.scrollTop + sc.clientHeight) / RH) + OVER);
    if (!force && first === lastFirst && last === lastLast) return; lastFirst = first; lastLast = last;
    let h = ''; const ws = st.shownCols.map(colW);
    for (let i = first; i < last; i++) {
      const ri = st.vis[i], row = st.rows[ri];
      h += `<div class="dgr${st.sel.has(ri) ? ' sel' : ''}${i === st.cur ? ' cur' : ''}" data-i="${i}" style="top:${i * RH}px">` + st.shownCols.map((k, c) => `<div${canEdit(row, k) ? ' class="ed"' : ''} style="width:${ws[c]}px">${esc(schema.cellText(row, k) ?? '')}</div>`).join('') + '</div>';
    }
    rowsEl.innerHTML = h; head.style.transform = `translateX(${-sc.scrollLeft}px)`;
  }
  const canEdit = (row, k) => { const e = colDef[k] && colDef[k].edit; return !!e && (!e.when || e.when(row)); };
  function status() { $('.dgstat').textContent = st.sel.size ? `${st.sel.size} selected` : (st.vis.length ? 'Enter runs the current row' : 'no rows'); }
  function ensure(i) { const top = i * RH; if (top < sc.scrollTop) sc.scrollTop = top; else if (top + RH > sc.scrollTop + sc.clientHeight) sc.scrollTop = top + RH - sc.clientHeight; }
  function move(i, extend) {
    i = Math.max(0, Math.min(st.vis.length - 1, i)); if (st.vis.length === 0) return; st.cur = i;
    if (extend) { const a = Math.min(st.anchor, i), b = Math.max(st.anchor, i); st.sel = new Set(st.vis.slice(a, b + 1)); } else if (o.multi === false || st.sel.size <= 1) { st.sel.clear(); st.anchor = i; }
    ensure(i); render(true); status();
  }
  function run(action) {
    const idxs = st.sel.size ? st.vis.filter(i => st.sel.has(i)) : (st.vis.length ? [st.vis[st.cur]] : []); if (!idxs.length) return;
    const rows = idxs.map(i => st.rows[i]); if (o.closeOnRun) close(); (action?.run || o.onRun)?.(rows, idxs);
  }
  let closed = false, liveT = 0, syncT = 0, ro = null;
  const cleanup = () => { if (closed) return; closed = true; clearTimeout(liveT); clearInterval(syncT); ro && ro.disconnect(); endEdit(false); o.onClose?.(); };
  const close = () => { if (window.__dock && window.__dock.has(pid)) window.__dock.close(pid); else { cleanup(); d.remove(); } };
  // ---- viewer link: selecting rows selects their elements live; a viewer selection highlights the rows that are fully selected
  const selKey = () => { const s = window.S && window.S.sel; if (!s) return ''; let h = 0; for (const i of s) h = (h * 31 + i) | 0; return s.size + ':' + h; };
  const selRows = () => st.sel.size ? st.vis.filter(i => st.sel.has(i)).map(i => st.rows[i]) : (st.vis.length ? [st.rows[st.vis[st.cur]]] : []);
  function fireLive() { if (!o.live) return; clearTimeout(liveT); liveT = setTimeout(() => { if (closed) return; o.live(selRows()); st.liveKey = selKey(); st.syncKey = st.liveKey; }, 60); }
  st.syncKey = selKey();      // only a selection change made after the panel opened highlights rows
  if (o.rowIx) syncT = setInterval(() => {
    if (closed || st.ed) return; const k = selKey(); if (k === st.syncKey) return; st.syncKey = k; if (k === st.liveKey) return;
    const S = window.S.sel; const ns = new Set(); st.vis.forEach(i => { const ix = o.rowIx(st.rows[i]); if (ix && ix.length && ix.every(x => S.has(x))) ns.add(i); });
    st.sel = ns; if (ns.size) { st.cur = st.vis.findIndex(i => ns.has(i)); ensure(st.cur); } render(true); status();
  }, 300);
  // ---- in-place editing
  function beginEdit(i, key, initial) {
    endEdit(false); const c = colDef[key]; if (!c || !c.edit || i < 0 || i >= st.vis.length) return false; const row = st.rows[st.vis[i]]; if (!canEdit(row, key)) return false;
    const ci = st.shownCols.indexOf(key); if (ci < 0) return false; ensure(i);
    const left = st.shownCols.slice(0, ci).reduce((a, k) => a + colW(k), 0), old = String(schema.cellText(row, key) ?? '');
    const doc = d.ownerDocument, el = c.edit.options ? doc.createElement('select') : doc.createElement('input'); el.className = 'dged';
    if (c.edit.options) { for (const op of c.edit.options) { const x = doc.createElement('option'); x.textContent = op; el.appendChild(x); } }
    el.style.cssText = `left:${left}px;top:${i * RH}px;width:${colW(key)}px`; sp.appendChild(el); el.value = initial ?? old; st.ed = {i, key, el, row, old, c}; st.curCol = key;
    el.focus(); if (el.select && initial == null) el.select();
    el.addEventListener('keydown', ev => {
      ev.stopPropagation();
      if (ev.key === 'Escape') { ev.preventDefault(); endEdit(false); q.focus(); } else if (ev.key === 'Enter') { ev.preventDefault(); commitEdit(null); } else if (ev.key === 'Tab') { ev.preventDefault(); commitEdit(ev.shiftKey ? 'prev' : 'next'); }
    });
    el.addEventListener('blur', () => { if (st.ed && st.ed.el === el && !st.ed.busy) commitEdit(null, true); });
    return true;
  }
  function endEdit() { const e = st.ed; if (!e) return; st.ed = null; e.dead = true; e.el.remove(); }
  function nextEditable(i, key, dir) {
    const cs = st.shownCols; let ci = cs.indexOf(key) + dir, r = i;
    for (let n = 0; n < cs.length * 2 + 2; n++) { if (ci >= cs.length) { ci = 0; r++; } else if (ci < 0) { ci = cs.length - 1; r--; } if (r < 0 || r >= st.vis.length) return null; if (canEdit(st.rows[st.vis[r]], cs[ci])) return [r, cs[ci]]; ci += dir; }
    return null;
  }
  async function commitEdit(move, blur) {
    const e = st.ed; if (!e || e.busy) return; const val = e.el.value, old = e.old, {row, key, c, i} = e;
    const finish = () => { if (!move) { if (!blur) q.focus(); return; } const nx = nextEditable(i, key, move === 'next' ? 1 : -1); nx ? beginEdit(nx[0], nx[1]) : q.focus(); };
    if (val === old) { endEdit(); finish(); return; }
    if (c.edit.type === 'number' && !Number.isFinite(+val)) { e.el.classList.add('bad'); e.el.title = 'not a number'; return; }
    e.busy = true; e.el.disabled = true;
    const apply1 = async (v, prev) => { await c.edit.commit(row, v, prev); row[key] = v; if (!closed) render(true); };
    try { await apply1(val, old); } catch (err) { e.busy = false; e.el.disabled = false; e.el.classList.add('bad'); const m = String((err && err.message) || err); e.el.title = m; $('.dgstat').textContent = 'edit refused: ' + m; $('.dgstat').classList.add('dgerr'); e.el.focus(); return; }
    $('.dgstat').classList.remove('dgerr'); endEdit(); status();
    const U = window.__undo, say = t => { const x = document.querySelector('#cmdOut'); if (x) { x.textContent = t; x.style.color = ''; } };
    if (U && U.push) U.push({label: `edit ${c.label ?? key}: ${old} -> ${val}`, undo: () => apply1(old, val).catch(er => say('undo of edit failed: ' + (er.message || er))), redo: () => apply1(val, old).catch(er => say('redo of edit failed: ' + (er.message || er)))});
    say(`${c.label ?? key} set to "${val}"`); o.onEdit?.(row, key, val, old); finish();
  }
  function onKey(e) {
    if (st.ed) return;            // the cell editor handles its own keys
    const page = Math.max(1, Math.floor(sc.clientHeight / RH) - 1);
    if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); close(); return; }
    if (e.key === 'Enter') { e.preventDefault(); e.stopPropagation(); run(); return; }
    if (e.key === 'F2') { e.preventDefault(); e.stopPropagation(); const k = st.curCol && canEdit(st.rows[st.vis[st.cur]], st.curCol) ? st.curCol : st.shownCols.find(k => st.vis.length && canEdit(st.rows[st.vis[st.cur]], k)); if (k) beginEdit(st.cur, k); return; }
    const nav = {ArrowDown: () => st.cur + 1, ArrowUp: () => st.cur - 1, PageDown: () => st.cur + page, PageUp: () => st.cur - page}[e.key] || ((e.key === 'Home' && e.ctrlKey) ? () => 0 : (e.key === 'End' && e.ctrlKey) ? () => st.vis.length - 1 : null);
    if (nav) { e.preventDefault(); e.stopPropagation(); move(nav(), e.shiftKey && o.multi !== false); fireLive(); return; }
    if (e.key === ' ' && e.ctrlKey && o.multi !== false) { e.preventDefault(); const ri = st.vis[st.cur]; st.sel.has(ri) ? st.sel.delete(ri) : st.sel.add(ri); render(true); status(); fireLive(); return; }
    if ((e.key === 'a' || e.key === 'A') && e.ctrlKey && o.multi !== false) { e.preventDefault(); st.sel = new Set(st.vis); render(true); status(); fireLive(); return; }
    if (d.ownerDocument.activeElement !== q && e.key.length === 1 && !e.ctrlKey && !e.metaKey && !e.altKey) q.focus();
    e.stopPropagation();   // the viewer's own single-key shortcuts must not fire while typing in the panel
  }
  d.addEventListener('keydown', onKey);
  q.addEventListener('input', () => { st.query = q.value; sc.scrollTop = 0; recompute(); });
  sc.addEventListener('scroll', () => render(false));
  rowsEl.addEventListener('mousedown', e => {
    const r = e.target.closest('.dgr'); if (!r) return; e.preventDefault(); const i = +r.dataset.i, ri = st.vis[i];
    if (o.multi === false || !(e.ctrlKey || e.shiftKey || e.metaKey)) { st.sel = new Set([ri]); st.anchor = i; } else if (e.shiftKey) { const a = Math.min(st.anchor, i), b = Math.max(st.anchor, i); st.sel = new Set(st.vis.slice(a, b + 1)); } else { st.sel.has(ri) ? st.sel.delete(ri) : st.sel.add(ri); st.anchor = i; }
    const cell = e.target.closest('.dgr > div'); if (cell) st.curCol = st.shownCols[[...cell.parentNode.children].indexOf(cell)];
    st.cur = i; render(true); status(); q.focus(); fireLive();
    if (e.detail === 2) { const k = st.curCol; if (k && canEdit(st.rows[ri], k)) beginEdit(i, k); else run(); }      // double-click (detected on mousedown: the re-render above replaces the nodes, so a dblclick event would not reach the cell)
  });
  head.addEventListener('mousedown', e => {
    const z = e.target.closest('.dgrz'); if (!z) return; e.preventDefault(); e.stopPropagation(); const k = z.dataset.k, x0 = e.clientX, w0 = colW(k);
    const mv = ev => { widths[k] = Math.max(40, w0 + ev.clientX - x0); renderHead(); sp.style.width = st.shownCols.reduce((a, c) => a + colW(c), 0) + 'px'; render(true); };
    const up = () => { const w = W(); w.removeEventListener('mousemove', mv); w.removeEventListener('mouseup', up); st.justResized = true; setTimeout(() => st.justResized = false, 50); persist(); };
    const w = W(); w.addEventListener('mousemove', mv); w.addEventListener('mouseup', up);
  });
  head.addEventListener('click', e => { if (st.justResized || e.target.closest('.dgrz')) return; const h = e.target.closest('.dgh'); if (!h) return; const k = h.dataset.k; if (st.sortKey === k) st.sortDesc = !st.sortDesc; else { st.sortKey = k; st.sortDesc = false; } recompute(); });
  head.addEventListener('contextmenu', e => { const h = e.target.closest('.dgh'); if (!h) return; e.preventDefault(); st.hidden.add(h.dataset.k); persist(); recompute(); });
  head.addEventListener('dragstart', e => { const h = e.target.closest('.dgh'); if (h) e.dataTransfer.setData('text/plain', h.dataset.k); });
  head.addEventListener('dragover', e => e.preventDefault());
  head.addEventListener('drop', e => { e.preventDefault(); const from = e.dataTransfer.getData('text/plain'), h = e.target.closest('.dgh'); if (!h || !from || from === h.dataset.k) return; const ord = st.order.filter(k => k !== from); ord.splice(ord.indexOf(h.dataset.k), 0, from); st.order = ord; persist(); recompute(); });
  $('.dgrun').onclick = () => run();
  for (const a of o.actions || []) { const b = document.createElement('button'); b.textContent = a.label; b.onclick = () => run(a); $('.dgacts').appendChild(b); }
  recompute();
  const D = window.__dock; if (D) D.open({id: pid, title: o.title || 'Select', el: d, grp: 'grid', defH: 320, onClose: cleanup}); else document.body.appendChild(d);
  render(true);      // the scroll area has its real height only now that the panel is in the dock
  if (typeof ResizeObserver === 'function') { ro = new ResizeObserver(() => { if (!closed) render(true); }); ro.observe(sc); }      // the viewport only has a height once the panel is docked / resized
  if (o.focus !== false) q.focus();
  const api = {close, state: st, el: d, beginEdit, setRows(rows) { st.rows = rows; recompute(); }, setQuery(s) { q.value = s; st.query = s; recompute(); }};
  window.__dg = api; return api;
}
window.__openGrid = openGrid;
