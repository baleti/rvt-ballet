// Class A Revit shortcuts that only need existing viewer state (see docs/revit-shortcuts-status.md). One small function per shortcut,
// registered into window.__rbShortcuts.IMPL by shortcuts.js. Camera: window.__camera / __controls / __scene; state: window.S.
const $ = s => document.querySelector(s), S = () => window.S, cam = () => window.__camera, ctl = () => window.__controls;
const refresh = () => { window.refreshState && window.refreshState(); const b = $('#tabs button[data-t="' + S().tab + '"]'); if (b) b.click(); };
const say = t => { const o = $('#cmdOut'); if (o) o.textContent = t; };
const selCats = () => { const s = S(); return [...new Set([...s.sel].map(i => s.meta.elements[i][2] || '(no category)'))]; };

// ---- zoom and previous view (ZP/ZC). History is pushed when the user starts moving the camera and before each zoom shortcut.
const hist = [];
const snap = () => ({p: cam().position.clone(), t: ctl().target.clone(), fov: cam().fov});
const push = () => { hist.push(snap()); if (hist.length > 30) hist.shift(); };
const setupHist = () => { if (ctl() && !setupHist.done) { setupHist.done = 1; ctl().addEventListener('start', push); } };
const zoomBy = k => { setupHist(); push(); const c = cam(), t = ctl().target, v = c.position.clone().sub(t); c.position.copy(t).addScaledVector(v, k); ctl().update(); };
const prevView = () => { const h = hist.pop(); if (!h) return say('no previous view'); cam().position.copy(h.p); ctl().target.copy(h.t); ctl().update(); };
const zoomOut = () => zoomBy(2), zoomIn = () => zoomBy(0.5);

// ---- temporary hide / isolate by category of the selection (HC IC), reveal hidden (RH), hide category (VH)
const hideCat = () => { const c = selCats(); if (!c.length) return say('select something first'); c.forEach(x => S().catHidden.add(x)); S().sel.clear(); refresh(); say('category hidden: ' + c.join(', ')); };
const isoCat = () => { const s = S(), c = selCats(); if (!c.length) return say('select something first'); s.catHidden = new Set([...s.byCat.keys()].filter(x => !c.includes(x))); refresh(); say('isolated category: ' + c.join(', ')); };
let revealed = null;
const reveal = () => {
  const s = S();
  if (revealed) { s.hidden = revealed.h; s.catHidden = revealed.c; revealed = null; say('hidden elements hidden again'); }
  else { revealed = {h: s.hidden, c: s.catHidden}; s.hidden = new Uint8Array(s.N); s.catHidden = new Set(); say('revealing hidden elements (RH again to restore)'); }
  refresh();
};

// ---- visibility / graphics (VG VV): the Model tree has the per-category visibility checkboxes
const visGraphics = () => { const l = $('#left'); l.hidden = false; window.dispatchEvent(new Event('resize')); $('#tabs button[data-t="tree"]').click(); const r2 = $('input[name=tm][value=category]'); if (r2 && !r2.checked) r2.click(); say('Visibility: tick categories in the Model tree'); };
const nextTab = () => { const b = [...document.querySelectorAll('#tabs button')], i = b.findIndex(x => x.classList.contains('on')); b[(i + 1) % b.length].click(); };

// ---- canvas theme (CA) and navigation (32 / 3O)
let bg0 = null;
const theme = () => { const c = window.__scene.background; if (bg0 === null) { bg0 = c.getHex(); c.set(bg0 === 0 ? 0xdfe4ea : 0); say('canvas theme switched'); } else { c.set(bg0); bg0 = null; say('canvas theme restored'); } window.dispatchEvent(new Event('resize')); };
const nav = m => () => window.setNav && window.setNav(m);

// ---- snap overrides for measuring (SE end, SM mid, SN nearest, SC centre, SO none, SS back to all): window.__snapMode read by snapTo in app.js
const snapMode = m => () => { window.__snapMode = m; say('snap: ' + m); };

// ---- BX: section box fitted around the selection (30 cm margin), drives the existing section box sliders
const selBox = async () => {
  const s = S(); if (!s.sel.size) return say('select something first');
  const box = new window.THREE.Box3(); for (const i of s.sel) { const b = await window.bbOf(i); if (b) box.union(b); }
  if (box.isEmpty()) return say('selection has no extent');
  const mb = window.modelBox(); box.expandByScalar(0.3);
  for (const k of ['x', 'y', 'z']) { const lo = mb.min[k], w = (mb.max[k] - lo) || 1;
    $('#bx' + k + '0').value = Math.max(0, Math.round((box.min[k] - lo) / w * 1000)); $('#bx' + k + '1').value = Math.min(1000, Math.round((box.max[k] - lo) / w * 1000)); }
  const m = $('#secMode'); m.value = 'box'; m.dispatchEvent(new Event('change')); $('#secui').hidden = false; say('section box around selection');
};

// ---- ZS: zoom the open sheet to fit (calls fit() of the same-origin sheets page, the same as its 'f' key)
const zoomSheet = () => { const fr = $('#shFrame'); if (!S().sheetsOpen || !fr) return say('open Sheets first'); try { fr.contentWindow.fit(); say('sheet fitted'); } catch (e) { say('sheet page has no fit()'); } };

// ---- 3W walk / 3F fly: arrow keys move (Up/Down forward/back, Left/Right turn, PageUp/PageDown up/down), Escape leaves. Letters stay Revit shortcuts.
let walk = null;
const step = () => Math.max(0.5, cam().position.distanceTo(ctl().target) * 0.1);
addEventListener('keydown', e => {
  if (!walk || /INPUT|SELECT|TEXTAREA/.test(e.target.tagName)) return;
  const c = cam(), t = ctl().target, f = t.clone().sub(c.position); let mv = null, rot = 0;
  if (e.key === 'Escape') { walk = null; say('navigation: orbit'); return; }
  if (walk === 'walk') f.y = 0; if (f.lengthSq() < 1e-9) return; f.normalize();
  if (e.key === 'ArrowUp') mv = f.clone().multiplyScalar(step()); else if (e.key === 'ArrowDown') mv = f.clone().multiplyScalar(-step());
  else if (e.key === 'ArrowLeft') rot = 0.15; else if (e.key === 'ArrowRight') rot = -0.15;
  else if (e.key === 'PageUp') mv = c.up.clone().multiplyScalar(step()); else if (e.key === 'PageDown') mv = c.up.clone().multiplyScalar(-step()); else return;
  e.preventDefault();
  if (mv) { c.position.add(mv); t.add(mv); }
  if (rot) { const v = t.clone().sub(c.position).applyAxisAngle(c.up, rot); t.copy(c.position).add(v); }
  ctl().update();
}, true);
const nav3 = m => () => { walk = m; say((m === 'walk' ? 'walk' : 'fly') + ': arrow keys move, PageUp/PageDown up/down, Esc leaves'); };

// ---- TL thin lines: 3D lines are already 1 px (WebGL); on the sheets page every stroke becomes a constant 1 px line, like Revit's Thin Lines
const thinLines = () => {
  const fr = $('#shFrame'); if (!S().sheetsOpen || !fr) return say('Thin lines: 3D lines are already 1 px; open Sheets to toggle drawing lines');
  try { const d = fr.contentDocument; let st = d.getElementById('rbThin');
    if (st) { st.remove(); say('thin lines off'); } else { st = d.createElement('style'); st.id = 'rbThin'; st.textContent = 'svg *{stroke-width:1px !important;vector-effect:non-scaling-stroke}'; d.head.appendChild(st); say('thin lines on'); }
  } catch (e) { say('sheet page not reachable'); }
};

// ---- EOH / VOH halftone: selected elements (EOH) or all elements of the selected categories (VOH) drawn as ghosts; repeat to undo, SHOWALL clears
const halftone = ids => { const s = S(); s.half = s.half || new Set(); const all = ids.every(i => s.half.has(i)); ids.forEach(i => all ? s.half.delete(i) : s.half.add(i)); refresh(); say((all ? 'halftone removed: ' : 'halftone: ') + ids.length + ' elements'); };
const halfEl = () => S().sel.size ? halftone([...S().sel]) : say('select something first');
const halfCat = () => { const c = selCats(); if (!c.length) return say('select something first'); halftone(c.flatMap(x => S().byCat.get(x))); };

// ---- EOD override colour of the selected elements: each press takes the next colour of the list, after the last one the override is removed (SHOWALL clears all)
const PAL = [[230, 40, 40], [40, 160, 70], [40, 110, 230], [240, 150, 20], [150, 60, 200]];
const overrideColor = () => {
  const s = S(); if (!s.sel.size) return say('select something first'); if (!s.colData) return;
  const i0 = [...s.sel][0], cur = s.colData[i0 * 4 + 3] ? PAL.findIndex(c => c[0] === s.colData[i0 * 4] && c[1] === s.colData[i0 * 4 + 1]) : -1, nx = cur + 1;
  for (const i of s.sel) { const d = s.colData, o = i * 4; if (nx >= PAL.length) d[o + 3] = 0; else { d[o] = PAL[nx][0]; d[o + 1] = PAL[nx][1]; d[o + 2] = PAL[nx][2]; d[o + 3] = 255; } }
  s.colTex.needsUpdate = true; window.dispatchEvent(new Event('resize')); say(nx >= PAL.length ? 'colour override removed' : 'override colour ' + (nx + 1) + '/' + PAL.length);
};

// ---- VR view range (read-only): cut plane height and the stored range of the open plan view, in metres
const viewRange = () => {
  const v = S().openView, D = window.__rbShortcuts.dialog;
  if (!v || v.kind !== 'Plan' || !v.cut) return D('View range', [], 'Open a plan view (Views tab) first. Editing the view range is an authoring command and not available in the viewer.');
  const rows = [['Cut plane', v.cut.origin[2].toFixed(3) + ' m']]; Object.entries(v.range || {}).forEach(([k, x]) => { if (typeof x === 'number') rows.push([k, x.toFixed(3) + ' m']); });
  D('View range: ' + (v.name || 'plan view'), rows, 'Read-only. Heights in metres (Revit z).');
};

// ---- XS save the selection as a named filter, XL retrieve one (selects it), VF list / retrieve / delete. Stored per model in localStorage as Revit element ids.
const fkey = () => 'rbFilters:' + S().mid;
const fload = () => { try { return JSON.parse(localStorage.getItem(fkey()) || '{}'); } catch (e) { return {}; } };
const fsave = f => { try { localStorage.setItem(fkey(), JSON.stringify(f)); } catch (e) {} };
const saveFilter = () => {
  const s = S(); if (!s.sel.size) return say('select something first'); const f = fload(), n = 'Filter ' + (Object.keys(f).length + 1);
  f[n] = [...s.sel].map(i => s.meta.elements[i][0]); fsave(f); window.__rbFilters = f; say('saved selection filter "' + n + '" (' + s.sel.size + ' elements)');
};
const applyFilter = ids => { const s = S(), want = new Set(ids.map(String)); s.sel = new Set(); s.meta.elements.forEach((el, i) => { if (want.has(String(el[0]))) s.sel.add(i); }); refresh(); say(s.sel.size + ' elements selected'); };
const filterList = () => {
  const f = fload(), names = Object.keys(f), D = window.__rbShortcuts.dialog;
  D('Selection filters', names.map(n => [n, f[n].length + ' elements', `<button data-f="${n}" class="fsel">select</button> <button data-f="${n}" class="fdel">delete</button>`]), names.length ? 'Saved with XS. Stored in this browser, per model.' : 'No filters yet: select elements and type XS.');
  document.querySelectorAll('#kdlg .fsel').forEach(b => b.onclick = () => { applyFilter(f[b.dataset.f]); $('#kdlg').remove(); });
  document.querySelectorAll('#kdlg .fdel').forEach(b => b.onclick = () => { delete f[b.dataset.f]; fsave(f); filterList(); });
};

// ---- GD graphic display options: one dialog over the existing display toggles (their toolbar buttons), live state shown as on / off
const GDOPT = [['#bShadow', 'Sun shadows'], ['#bTex', 'Texture bitmaps'], ['#bFid', 'Colour by geometry fidelity'], ['#bMat', 'Colour by material']];
const graphicDisplay = () => {
  const on = sel => $(sel).classList.contains('on'), D = window.__rbShortcuts.dialog;
  D('Graphic display options', GDOPT.map(([sel, n]) => [sel, n, `<button class="gdt" data-s="${sel}">${on(sel) ? 'on' : 'off'}</button>`]), 'Same toggles as the toolbar buttons. Canvas colour: type CA. Visual style: WF HL SD RE.');
  document.querySelectorAll('#kdlg .gdt').forEach(b => b.onclick = () => { $(b.dataset.s).click(); graphicDisplay(); });
};

// ---- S2 snap to the midpoint between two picked points: the next two measure picks are replaced by their midpoint (one measure point)
const midBetween = () => { window.__snapS2 = []; say('S2: pick two points, the midpoint becomes the measure point (turn measuring on with DI)'); };

const V = {S2: midBetween, GD: graphicDisplay, XS: saveFilter, XL: filterList, VF: filterList, VR: viewRange, EOD: overrideColor, EOH: halfEl, VOH: halfCat, TL: thinLines, '3W': nav3('walk'), '3F': nav3('fly'), ZS: zoomSheet, BX: selBox, SE: snapMode('end'), SM: snapMode('mid'), SN: snapMode('near'), SC: snapMode('center'), SO: snapMode('none'), SS: snapMode('all'), SP: snapMode('perp'), ZO: zoomOut, ZV: zoomOut, ZR: zoomIn, ZZ: zoomIn, ZP: prevView, ZC: prevView, HC: hideCat, VH: hideCat, IC: isoCat, RH: reveal,
  VG: visGraphics, VV: visGraphics, TW: nextTab, CA: theme, 32: nav('revit'), '3O': nav('orbit')};
const reg = () => { const R = window.__rbShortcuts; if (!R) return setTimeout(reg, 20); Object.assign(R.IMPL, V); const t = setInterval(() => { setupHist(); if (setupHist.done) clearInterval(t); }, 200); };
reg();
