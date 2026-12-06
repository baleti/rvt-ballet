// revit-ballet commands in the viewer (read-only ones), each a DataGrid (datagrid.js) over S.meta, acting through window.__winsel.setSelection / window.__rbCmd / window.openView.
// Command line: type the revit-ballet class name or its shortcut (SCV, STV, WWD ...) + Enter; add `?` for the list (RBCMDS). Shortcuts are registered into shortcuts.js IMPL at load.
// Status table: docs/revit-commands-status.md. GUID-only shortcut -> class map: revit-ballet-shortcuts.json (tools/gen_shortcut_map.py).
import { openGrid } from './datagrid.js';
import { viewElementIds, viewGraphics, indexOfId, drawableKind } from './viewsets.js';
const S = () => window.S, say = (t, err) => { const o = document.querySelector('#cmdOut'); if (o) { o.textContent = t; o.style.color = err ? 'var(--b-error)' : ''; } };
const EL = () => (S() && S().meta && S().meta.elements) || [];
const need = () => S() && S().meta && S().meta.elements ? true : (say('no model loaded', true), false);
let curCmd = '';      // class name of the command being run: labels its undo-tree step
const U = () => window.__undo, sleep = ms => new Promise(r => setTimeout(r, ms));
// undo.js records selection / hide / isolate changes on its own after ~0.25 s; give that step the command's name instead of "select N". Needs window.__undo (absent: no-op).
const tagStep = async label => { const u = U(); if (!u || !u.current) return; const id0 = u.current.id; for (let k = 0; k < 14; k++) { await sleep(150); if (u.current.id !== id0) { u.current.label = label; window.dispatchEvent(new Event('undo-changed')); return; } } };
const sel = ids => { window.__winsel.setSelection(ids); if (curCmd) tagStep(curCmd + ': ' + ids.length + ' selected'); };
// state outside undo.js's snapshots (opened view, saved sets) goes on the tree explicitly through window.__undo.push
const pushStep = (label, undo, redo) => { const u = U(); if (u && u.push) u.push({label, undo, redo}); };
const run = l => window.__rbCmd && window.__rbCmd(l);
const visible = i => { const s = S(), el = EL()[i], cat = el[2]; return !s.hidden[i] && !(cat && s.catHidden.has(cat)) && !(s.lvlHidden.size && s.lvlHidden.has(el[5] || '')) && (!s.isolate || s.isolate.has(i)); };
const shown = i => visible(i) && EL()[i][6] !== 'none';      // visible and has geometry in the viewer
const idxAll = () => EL().map((_, i) => i), idxVis = () => idxAll().filter(shown);
// "in view" like Revit: the elements that draw in the open plan / section / elevation / drafting view (viewsets.js, server view scene), minus what the user hid / isolated away;
// for a 3D view (no per-view set exists) or no open view it falls back to what is currently visible in the viewer. Resolves to {ix, src}.
const inViewIdx = async () => { const v = S().openView;
  if (drawableKind(v)) { try { const ids = await viewElementIds(v.id, say); if (ids) return {ix: [...ids].map(indexOfId).filter(i => i != null && visible(i)), src: 'view "' + v.name + '"'}; } catch (e) { say(String(e.message || e) + ' - using the visible elements', true); } }
  return {ix: idxVis(), src: v ? '3D view "' + v.name + '" (visible elements)' : 'visible elements (no view open)'}; };
const group = (idx, keyf) => { const m = new Map(); for (const i of idx) { const k = keyf(EL()[i]); if (k == null || k === '') continue; (m.get(k) || m.set(k, []).get(k)).push(i); } return m; };
const selectAndDo = (idx, how) => { const s = S(); if (how === 'isolate') { if (s.isolate) run('isolate'); window.__winsel.setSelection(idx); run('isolate'); tagStep(curCmd + ': isolate ' + idx.length); } else if (how === 'hide') { window.__winsel.setSelection(idx); run('hide'); tagStep(curCmd + ': hide ' + idx.length); } else sel(idx); say(idx.length + ' element' + (idx.length === 1 ? '' : 's') + (how ? ' ' + how + (how === 'hide' ? 'n' : 'd') : ' selected')); };
const elemActions = pick => [{label: 'Isolate', run: (rows) => selectAndDo(pick(rows), 'isolate')}, {label: 'Hide', run: (rows) => selectAndDo(pick(rows), 'hide')}];
const elemGrid = (title, rows, columns, idxOf) => openGrid({title, rows, columns, onRun: rs => selectAndDo(rs.flatMap(idxOf)), actions: elemActions(rs => rs.flatMap(idxOf)), live: rs => window.__winsel.setSelection(rs.flatMap(idxOf)), rowIx: row => idxOf(row)});

// ---- element pickers (SelectBy*): group by category / type / material-less fields of the meta element table
const byCategory = async inView => { if (!need()) return; const iv = inView && await inViewIdx(); const g = group(inView ? iv.ix : idxAll(), e => e[2]); const rows = [...g].map(([c, ix]) => ({Category: c, Count: ix.length, _ix: ix})).sort((a, b) => a.Category.localeCompare(b.Category)); elemGrid(inView ? 'Select by category (' + iv.src + ')' : 'Select by category (document)', rows, ['Category', 'Count'], r => r._ix); };
const byType = async (inView, onlyCat) => { if (!need()) return; const iv = inView && await inViewIdx(); const g = group(inView ? iv.ix : idxAll(), e => e[4] ? (e[2] || '-') + '\u0000' + e[4] : null); const rows = [...g].map(([k, ix]) => { const [c, t] = k.split('\u0000'); return {Category: c, 'Type Name': t, Count: ix.length, _ix: ix}; }).sort((a, b) => a.Category.localeCompare(b.Category) || a['Type Name'].localeCompare(b['Type Name'])); elemGrid(inView ? 'Select family types (' + iv.src + ')' : 'Select family types (document)', rows, ['Category', 'Type Name', 'Count'], r => r._ix); };
const byLevel = () => { if (!need()) return; const g = group(idxAll(), e => e[5]); const lv = (S().meta.levels || []); const rows = [...g].map(([n, ix]) => ({Level: n, Elevation: (lv.find(l => l.name === n) || {}).elev?.toFixed(2) ?? '', Count: ix.length, _ix: ix})).sort((a, b) => (+a.Elevation || 0) - (+b.Elevation || 0)); elemGrid('Select by associated level', rows, ['Level', 'Elevation', 'Count'], r => r._ix); };
const byClass = async inView => { if (!need()) return; const iv = inView && await inViewIdx(); const g = group(inView ? iv.ix : idxAll(), e => e[1]); const rows = [...g].map(([c, ix]) => ({Class: c, Count: ix.length, _ix: ix})).sort((a, b) => a.Class.localeCompare(b.Class)); elemGrid('Select by class' + (inView ? ' (' + iv.src + ')' : ''), rows, ['Class', 'Count'], r => r._ix); };
const selectAllInView = async () => { if (!need()) return; const iv = await inViewIdx(); sel(iv.ix); say(iv.ix.length + ' elements selected in ' + iv.src); };
// ---- edit backend: the pending-edit pipeline (POST /api/m/<mid>/edit {op:'set_string', eid, field | param, value, match}, GET /edits, GET /saveinfo.name_edit). A server without it (404 on /edits) leaves every column read-only.
// Wired (needs that backend): view Name (DBView.m_viewName), sheet Name (same field, unverified for sheets), sheet Number (by-name parameter, needs name_edit), level Name (DatumPlane.m_text, the writer currently refuses it: dependents).
// Not editable anywhere yet: level Elevation, element Type/Level, view template / visibility (no set_num / set_int / change_type route reaches the viewer API).
const editCaps = async () => { try { const m = S().mid, r = await fetch('/api/m/' + m + '/edits'); if (!r.ok) return null; let si = {}; try { si = await (await fetch('/api/m/' + m + '/saveinfo')).json(); } catch (e) {} return {nameEdit: !!si.name_edit}; } catch (e) { return null; } };
const postEdit = async body => { const r = await fetch('/api/m/' + S().mid + '/edit', {method: 'POST', headers: {'content-type': 'application/json'}, body: JSON.stringify(body)}); let j = null; try { j = await r.json(); } catch (e) {} if (!r.ok || (j && j.ok === false)) throw new Error((j && (j.error || j.message)) || 'HTTP ' + r.status); return j; };
const strEdit = (field, eidOf, after) => ({type: 'text', commit: async (row, v, old) => { await postEdit({op: 'set_string', eid: eidOf(row), field, value: v, match: old}); after && after(row, v); }});
const paramEdit = (param, eidOf, after) => ({type: 'text', commit: async (row, v) => { await postEdit({op: 'set_string', eid: eidOf(row), param, value: v}); after && after(row, v); }});
const setViewName = (r, v) => { const x = (S().meta.views || []).find(w => w.id === r.Id); if (x) x.name = v; };
const levels = async () => { if (!need()) return; const ed = await editCaps(); const lv = S().meta.levels || []; openGrid({title: 'Levels', rows: lv.map(l => ({Name: l.name, Elevation: l.elev.toFixed(3), Id: l.id})), columns: [{key: 'Name', edit: ed && strEdit('DatumPlane.m_text', r => r.Id, (r, v) => { const l = lv.find(x => x.id === r.Id); if (l) l.name = v; })}, 'Elevation', 'Id'], live: rs => window.__winsel.setSelection(rs.map(r => EL().findIndex(e => e[0] === r.Id)).filter(i => i >= 0)), rowIx: row => { const i = EL().findIndex(e => e[0] === row.Id); return i < 0 ? [] : [i]; }, onRun: rs => { const ix = rs.map(r => EL().findIndex(e => e[0] === r.Id)).filter(i => i >= 0); sel(ix); say(ix.length + ' level' + (ix.length === 1 ? '' : 's') + ' selected'); }}); };
// ---- views / sheets
const hist = []; setInterval(() => { const v = S() && S().openView; if (v && hist[0] !== v.id) { hist.unshift(v.id); hist.length = Math.min(hist.length, 50); } }, 700);
const viewRows = (vs, nameOnly) => vs.map(v => ({Name: v.name, Kind: v.kind || '', Template: v.template ? 'yes' : '', Scale: v.scale ? Math.round(v.scale) : '', Camera: v.origin ? 'yes' : 'no', Id: v.id}));
const openViewRow = r => { const v = (S().meta.views || []).find(x => x.id === r.Id); if (!v) return; if (!v.origin) { say('"' + v.name + '" stores no camera (cannot open in the viewer)', true); return; } const prev = S().openView; window.openView(v); say('view: ' + v.name); pushStep(curCmd + ': open view ' + v.name, () => { if (prev) window.openView(prev); else document.querySelector('#vbOff')?.click(); }, () => window.openView(v)); };
const views = async (title, filter, order) => { if (!need()) return; const ed = await editCaps(); let vs = (S().meta.views || []).filter(filter || (() => true)); if (order) vs = order(vs); openGrid({title, rows: viewRows(vs), columns: [{key: 'Name', edit: ed && strEdit('DBView.m_viewName', r => r.Id, setViewName)}, 'Kind', 'Template', 'Scale', 'Camera', 'Id'], multi: false, onRun: rs => openViewRow(rs[0])}); };
const viewsByHistory = () => views('Switch view (history)', null, vs => { const rank = id => { const k = hist.indexOf(id); return k < 0 ? 1e9 : k; }; return [...vs].sort((a, b) => rank(a.id) - rank(b.id)); });
const viewTemplates = async () => { if (!need()) return; const ed = await editCaps(); const vs = (S().meta.views || []).filter(v => v.template); openGrid({title: 'View templates', rows: viewRows(vs), columns: [{key: 'Name', edit: ed && strEdit('DBView.m_viewName', r => r.Id, setViewName)}, 'Kind', 'Scale', 'Id'], multi: false, onRun: rs => openViewRow(rs[0])}); };
const sheets = async () => { if (!need()) return; const ed = await editCaps(); const sh = S().meta.sheets || []; openGrid({title: 'Sheets', rows: sh.map(s => ({Number: s.number, Name: s.name, Views: (s.views || []).length, 'View names': (s.views || []).join(', '), Issued: s.issued || '', 'Drawn By': s.drawnBy || '', Id: s.id})), columns: [{key: 'Number', edit: ed && ed.nameEdit && paramEdit('Sheet Number', r => r.Id, (r, v) => { const x = (S().meta.sheets || []).find(w => w.id === r.Id); if (x) x.number = v; })}, {key: 'Name', edit: ed && strEdit('DBView.m_viewName', r => r.Id, (r, v) => { const x = (S().meta.sheets || []).find(w => w.id === r.Id); if (x) x.name = v; })}, 'Views', 'Issued', 'Drawn By', 'View names', 'Id'], multi: false,
  onRun: rs => { const i = EL().findIndex(e => e[0] === rs[0].Id); if (i >= 0) sel([i]); else say('sheet ' + rs[0].Number + ' has no element row', true); if (typeof window.openSheets === 'function') window.openSheets(''); } }); };
// ---- selection sets (per model, localStorage; element ids so they survive reloads)
const SK = () => 'rb.selsets.' + (S() && S().mid);
const loadSets = () => { try { return JSON.parse(localStorage.getItem(SK()) || '{}'); } catch (e) { return {}; } };
const saveSets = o => { try { localStorage.setItem(SK(), JSON.stringify(o)); } catch (e) { say('cannot store selection set (storage blocked)', true); } };
const saveSelection = (name) => { if (!need()) return; const s = S(); if (!s.sel.size) return say('select something first', true); name = (name || '').trim() || 'Set ' + new Date().toISOString().slice(0, 16).replace('T', ' ');
  const o = loadSets(); o[name] = [...s.sel].map(i => EL()[i][0]); const was = loadSets()[name]; saveSets(o); say('saved selection set "' + name + '" (' + o[name].length + ' elements)');
  pushStep('save selection set ' + name, () => { const q = loadSets(); if (was) q[name] = was; else delete q[name]; saveSets(q); }, () => { const q = loadSets(); q[name] = o[name]; saveSets(q); }); };
const selSets = (title, how) => { if (!need()) return; const o = loadSets(), idx = new Map(EL().map((e, i) => [e[0], i]));
  const rows = Object.entries(o).map(([n, ids]) => ({Name: n, Count: ids.length, _ix: ids.map(id => idx.get(id)).filter(i => i != null)}));
  if (!rows.length) return say('no selection sets saved for this model (SAVESELECTION name)', true);
  openGrid({title, rows, columns: ['Name', 'Count'], onRun: rs => selectAndDo(rs.flatMap(r => r._ix), how), actions: [{label: 'Delete', run: rs => { const o2 = loadSets(); rs.forEach(r => delete o2[r.Name]); saveSets(o2); say('deleted ' + rs.length + ' set(s)'); }}]}); };
// ---- batch 2: element lists by class / category pattern, plus a few selection helpers
const elemList = async (title, test, visibleOnly) => { if (!need()) return; const iv = visibleOnly && await inViewIdx(); const ix = (visibleOnly ? iv.ix : idxAll()).filter(i => test(EL()[i])); if (visibleOnly) title += ' (' + iv.src + ')';
  if (!ix.length) return say(title + ': no matching elements in this model', true);
  openGrid({title, rows: ix.map(i => { const e = EL()[i]; return {Id: e[0], Class: e[1] || '', Category: e[2] || '', Name: e[3] || '', Type: e[4] || '', Level: e[5] || '', _i: i}; }), columns: ['Id', 'Class', 'Category', 'Name', 'Type', 'Level'],
    onRun: rs => selectAndDo(rs.map(r => r._i)), actions: elemActions(rs => rs.map(r => r._i)), live: rs => window.__winsel.setSelection(rs.map(r => r._i)), rowIx: row => [row._i]}); };
const rx = (re, f) => e => re.test(String(e[f] ?? ''));
const last300 = () => { if (!need()) return; const ix = idxAll().sort((a, b) => EL()[b][0] - EL()[a][0]).slice(0, 300); sel(ix); say(ix.length + ' elements with the highest ids selected (Revit ids grow with creation)'); };
const deselectRandomly = () => { if (!need()) return; const s = [...S().sel]; if (!s.length) return say('select something first', true); const k = Math.floor(s.length / 2); for (let i = s.length - 1; i > 0; i--) { const j = Math.floor(Math.random() * (i + 1)); [s[i], s[j]] = [s[j], s[i]]; } sel(s.slice(k)); say('deselected ' + k + ' of ' + s.length + ' at random'); };
const openedViews = () => { if (!need()) return; const vs = (S().meta.views || []).filter(v => hist.includes(v.id)).sort((a, b) => hist.indexOf(a.id) - hist.indexOf(b.id)); if (!vs.length) return say('no view opened in this session yet', true); openGrid({title: 'Views opened in this session', rows: viewRows(vs), columns: ['Name', 'Kind', 'Scale', 'Id'], multi: false, onRun: rs => openViewRow(rs[0])}); };
const viewportsOf = () => elemList('Viewports', rx(/^Viewport$/, 1));
const BATCH2 = [
  ['SelectSchedules', 'Schedules', () => elemList('Schedules', rx(/Schedule/, 1)), []], ['SelectLinkedModels', 'Linked models', () => elemList('Linked models', rx(/^RvtLinkInstance$|RevitLinkInstance/, 1)), []],
  ['SelectAllRevisionCloudsInDocument', 'Revision clouds (document)', () => elemList('Revision clouds', rx(/Cloud/i, 1)), []], ['SelectAllVisibleRevisionCloudsInDocument', 'Revision clouds (visible)', () => elemList('Revision clouds', rx(/Cloud/i, 1), true), []],
  ['FilterRevisionClouds', 'Filter revision clouds', () => elemList('Revision clouds', rx(/Cloud/i, 1)), []], ['SelectDetailGroups', 'Detail groups', () => elemList('Detail groups', rx(/Group/i, 1)), []],
  ['SelectDetailGroupsInCurrentView', 'Detail groups (visible)', () => elemList('Detail groups', rx(/Group/i, 1), true), []], ['SelectByModelGroupsInDocument', 'Model groups (document)', () => elemList('Model groups', rx(/Group/i, 1)), ['SGD']],
  ['SelectByModelGroupsInView', 'Model groups (in view)', () => elemList('Model groups', rx(/Group/i, 1), true), ['SGV']], ['SelectSheetByTitleBlock', 'Title blocks', () => elemList('Title blocks', rx(/Title ?Block/i, 2)), []],
  ['SelectViewportOfSheet', 'Viewports', viewportsOf, []], ['SelectViewportOfView', 'Viewports', viewportsOf, []], ['FilterDoors', 'Doors', () => elemList('Doors', rx(/^Doors$/i, 2)), []], ['ListAllTypesInDocument', 'All types in document', () => byType(false), []],
  ['SelectLast300Created', 'Last 300 created', last300, []], ['DeselectRandomly', 'Deselect half at random', deselectRandomly, []], ['SelectOpenedViews', 'Views opened this session', openedViews, []],
];
// ---- batch 3: the viewer holds one model, so the *InSession / *InNetwork variants are the document ones; *InView extras
const ALIASES = [['SelectByCategoriesInSession', 'SelectByCategoriesInDocument'], ['SelectByCategoriesInNetwork', 'SelectByCategoriesInDocument'], ['SelectByCategoriesInView', null],
  ['SelectByMaterialInSession', null], ['OpenViewInSession', 'OpenViewInDocument'], ['OpenViewInNetwork', 'OpenViewInDocument'], ['SwitchViewInSession', 'SwitchViewInDocument'], ['SwitchViewByHistoryInSession', 'SwitchViewByHistoryInDocument']];
const BATCH3 = [['SelectByClassInDocument', 'Select by class (document)', () => byClass(false), []], ['SelectByClassInView', 'Select by class (in view)', () => byClass(true), []],
  ['SelectViewsFromSets', 'Views (sets)', () => views('Views'), []],
  ['SelectTextNotes', 'Text notes', () => elemList('Text notes', rx(/^TextNote$/, 1)), []], ['SelectGrids', 'Grids', () => elemList('Grids', rx(/^Grid$/, 1)), []]];

// ---- batch 4: per-view sets (viewsets.js), viewports, graphic overrides, view templates, bounding boxes
const vcViews = async () => { try { return (await (await fetch('/api/m/' + S().mid + '/vc/views')).json()).views || []; } catch (e) { return []; } };
const drawableViews = () => (S().meta.views || []).filter(v => drawableKind(v) && !v.template);
const selectInViews = async () => { if (!need()) return; const vs = drawableViews(); if (!vs.length) return say('this model has no plan / section / drafting views', true);
  openGrid({title: 'Select all in views', rows: vs.map(v => ({Name: v.name, Kind: v.kind, Scale: v.scale ? Math.round(v.scale) : '', Id: v.id})), columns: ['Name', 'Kind', 'Scale', 'Id'],
    onRun: async rs => { const all = new Set(); let k = 0; for (const r of rs) { say('reading view ' + (++k) + ' of ' + rs.length + ': ' + r.Name); try { const ids = await viewElementIds(r.Id, say); if (ids) ids.forEach(id => all.add(id)); } catch (e) { return say(String(e.message || e), true); } }
      const ix = [...all].map(indexOfId).filter(i => i != null); sel(ix); say(ix.length + ' elements in ' + rs.length + ' view(s) selected'); }}); };
const viewsWithElements = async () => { if (!need()) return; const ids = [...S().sel].map(i => EL()[i][0]); if (!ids.length) return say('select elements first', true);
  const vs = drawableViews(), rows = []; let k = 0;
  for (const v of vs) { say('checking view ' + (++k) + ' of ' + vs.length + ': ' + v.name); let set = null; try { set = await viewElementIds(v.id, say); } catch (e) { say(String(e.message || e), true); return; } const n = set ? ids.filter(id => set.has(id)).length : 0; if (n) rows.push({Name: v.name, Kind: v.kind, 'Selected in view': n, Of: ids.length, Id: v.id}); }
  if (!rows.length) return say('none of the ' + ids.length + ' selected element(s) draws in a plan / section / drafting view', true);
  openGrid({title: 'Views where the selected elements are visible', rows, columns: ['Name', 'Kind', 'Selected in view', 'Of', 'Id'], multi: false, onRun: rs => openViewRow(rs[0])}); };
const lastSection = () => { if (!need()) return; const vs = (S().meta.views || []).filter(v => /^section/i.test(v.kind || '') && !v.template).sort((a, b) => b.id - a.id); if (!vs.length) return say('no section views', true); openViewRow({Id: vs[0].id}); };
const viewportMap = async () => { const M = window.__rbVpMap || (window.__rbVpMap = {}); if (M.mid === S().mid) return M.map; const vp = EL().map((e, i) => [e, i]).filter(([e]) => e[1] === 'Viewport'), map = new Map(); let k = 0;
  const work = async () => { while (k < vp.length) { const [e, i] = vp[k++]; try { const d = JSON.parse(await (await fetch('/api/m/' + S().mid + '/vc/element/' + e[0])).text()); const v = d.props && d.props.m_dbViewId; if (v != null && v < 4e9) map.set(i, v); } catch (er) {} } };
  await Promise.all([work(), work(), work(), work()]); Object.assign(M, {mid: S().mid, map}); return map; };
const viewOfViewport = async () => { if (!need()) return; say('reading viewports ...'); const map = await viewportMap(); if (!map.size) return say('no viewports found', true);
  const vname = id => ((S().meta.views || []).find(v => v.id === id) || {}).name || '';
  openGrid({title: 'Views of viewports', rows: [...map].map(([i, v]) => ({Viewport: EL()[i][0], Type: EL()[i][4] || '', View: vname(v), 'View id': v, _vi: indexOfId(v), _i: i})), columns: ['Viewport', 'Type', 'View', 'View id'],
    onRun: rs => { const ix = rs.map(r => r._vi).filter(i => i != null); sel(ix); say(ix.length + ' view element(s) selected'); }, actions: [{label: 'Open view', run: rs => rs[0] && openViewRow({Id: rs[0]['View id']})}]}); };
const viewportOfView = async () => { if (!need()) return; say('reading viewports ...'); const map = await viewportMap(); const vs = (S().meta.views || []).filter(v => [...map.values()].includes(v.id));
  if (!vs.length) return say('no view is placed on a sheet', true); openGrid({title: 'Viewports of views', rows: vs.map(v => ({Name: v.name, Kind: v.kind, Viewports: [...map].filter(([, x]) => x === v.id).length, Id: v.id})), columns: ['Name', 'Kind', 'Viewports', 'Id'],
    onRun: rs => { const ids = new Set(rs.map(r => r.Id)); const ix = [...map].filter(([, v]) => ids.has(v)).map(([i]) => i); sel(ix); say(ix.length + ' viewport(s) selected'); }}); };
const graphicOverrides = async () => { if (!need()) return; const v = S().openView; if (!drawableKind(v)) return say('open a plan / section / elevation / drafting view first (overrides are resolved per 2D view)', true);
  const g = await viewGraphics(v.id); if (!g) return say('no graphics data for "' + v.name + '" (sheets plug-in unavailable)', true);
  const ix = Object.keys(g.elements || {}).map(k => indexOfId(+k)).filter(i => i != null); if (!ix.length) return say('"' + v.name + '" has no per-element graphic overrides (' + ((g.filters || []).length) + ' view filter(s))', true); sel(ix); say(ix.length + ' element(s) with graphic overrides in "' + v.name + '" selected'); };
const viewFilters = async () => { if (!need()) return; const v = S().openView; if (!drawableKind(v)) return say('open a plan / section / elevation / drafting view first', true);
  const g = await viewGraphics(v.id); const f = (g && g.filters) || []; if (!f.length) return say('"' + v.name + '" has no view filters' + (g && g.template ? ' (template "' + g.template.name + '" ' + (g.template.controlled.includes('filters') ? 'controls filters' : 'does not control filters') + ')' : ''), true);
  openGrid({title: 'View filters of "' + v.name + '"', rows: f.map(x => ({Name: x.name || x.filter_name || x.id, Visible: x.visible === false ? 'no' : 'yes', Id: x.id ?? x.filter ?? ''})), columns: ['Name', 'Visible', 'Id'], multi: false, onRun: rs => { const i = indexOfId(+rs[0].Id); if (i != null) sel([i]); }}); };
const templateOfView = async () => { if (!need()) return; const vc = (await vcViews()).filter(v => v.template > 0 && v.template < 4e9 && !(S().meta.views.find(m => m.id === v.id) || {}).template); const tn = id => (S().meta.views.find(v => v.id === id) || {}).name || id;
  if (!vc.length) return say('no view uses a view template', true); openGrid({title: 'View template of view', rows: vc.map(v => ({View: v.name, Kind: v.kind, Template: tn(v.template), 'Template id': v.template, Id: v.id})), columns: ['View', 'Kind', 'Template', 'Template id', 'Id'],
    onRun: rs => { const ix = [...new Set(rs.map(r => indexOfId(r['Template id'])).filter(i => i != null))]; sel(ix); say(ix.length + ' view template element(s) selected'); }}); };
const viewsByTemplate = async () => { if (!need()) return; const vc = (await vcViews()).filter(v => v.template > 0 && v.template < 4e9); const tn = id => (S().meta.views.find(v => v.id === id) || {}).name || id; const g = new Map(); vc.forEach(v => (g.get(v.template) || g.set(v.template, []).get(v.template)).push(v));
  if (!g.size) return say('no view uses a view template', true); openGrid({title: 'View templates in use', rows: [...g].map(([t, vs]) => ({Template: tn(t), Views: vs.length, 'Names': vs.map(v => v.name).join(', '), _vs: vs})), columns: ['Template', 'Views', 'Names'],
    onRun: rs => { const ids = new Set(rs.flatMap(r => r._vs.map(v => v.id))); const ix = [...ids].map(indexOfId).filter(i => i != null); sel(ix); say(ix.length + ' view element(s) selected'); }}); };
const sheetsWithAllParameters = () => { if (!need()) return; const sh = S().meta.sheets || []; if (!sh.length) return say('no sheets', true); const keys = [...new Set(sh.flatMap(s => Object.keys(s)))].filter(k => k !== 'views');
  openGrid({title: 'Sheets (all stored fields)', rows: sh.map(s => Object.assign({}, ...keys.map(k => ({[k]: s[k] ?? ''})), {Views: (s.views || []).join(', ')})), columns: [...keys, 'Views'], multi: false, onRun: rs => { const i = indexOfId(rs[0].id); if (i != null) sel([i]); }}); };
const sheetsWithLegend = () => { if (!need()) return; const leg = new Set((S().meta.views || []).filter(v => /legend/i.test(v.kind || '')).map(v => v.name)); if (!leg.size) return say('this model has no legend views', true);
  const sh = (S().meta.sheets || []).filter(s => (s.views || []).some(n => leg.has(n))); if (!sh.length) return say('no legend is placed on a sheet', true); openGrid({title: 'Sheets with a legend', rows: sh.map(s => ({Number: s.number, Name: s.name, Legends: (s.views || []).filter(n => leg.has(n)).join(', '), Id: s.id})), columns: ['Number', 'Name', 'Legends', 'Id'], multi: false, onRun: rs => { const i = indexOfId(rs[0].Id); if (i != null) sel([i]); }}); };
const boundingBoxes = async () => { if (!need()) return; const ix = [...S().sel].slice(0, 300); if (!ix.length) return say('select elements first', true); say('reading bounding boxes ...'); const rows = []; let k = 0;
  const work = async () => { while (k < ix.length) { const i = ix[k++], e = EL()[i]; let bb = null; try { const d = JSON.parse(await (await fetch('/api/m/' + S().mid + '/el/' + i)).text()); bb = d.el && d.el.bb ? JSON.parse(d.el.bb) : null; } catch (er) {} const f = x => x == null ? '' : (+x).toFixed(3);
      rows.push({Id: e[0], Category: e[2] || '', Name: e[3] || e[4] || '', 'Min X': bb ? f(bb[0][0]) : '', 'Min Y': bb ? f(bb[0][1]) : '', 'Min Z': bb ? f(bb[0][2]) : '', 'Max X': bb ? f(bb[1][0]) : '', 'Max Y': bb ? f(bb[1][1]) : '', 'Max Z': bb ? f(bb[1][2]) : '', _i: i}); } };
  await Promise.all([work(), work(), work(), work()]); openGrid({title: 'Bounding boxes (feet, model coordinates)' + (S().sel.size > 300 ? ' - first 300 of ' + S().sel.size : ''), rows, columns: ['Id', 'Category', 'Name', 'Min X', 'Min Y', 'Min Z', 'Max X', 'Max Y', 'Max Z'], onRun: rs => sel(rs.map(r => r._i))}); };
const BATCH4 = [['SelectViewWhereElementIsVisible', 'Views where the selected elements are visible', viewsWithElements, []], ['SelectLastCreatedSection', 'Open the newest section view', lastSection, []],
  ['SelectViewOfViewport', 'View of a viewport', viewOfViewport, []], ['SelectViewportOfView', 'Viewports of views', viewportOfView, []], ['SelectWithGraphicOverridesInCurrentView', 'Elements with graphic overrides in the open view', graphicOverrides, []],
  ['SelectViewFilterOnViewOrViewTemplate', 'View filters of the open view', viewFilters, []], ['SelectViewTemplateOfView', 'View template of view', templateOfView, []], ['SelectViewsByViewTemplates', 'Views by view template', viewsByTemplate, []],
  ['ListSheetsWithAllParameters', 'Sheets with all stored fields', sheetsWithAllParameters, []], ['ListSheetWithLegend', 'Sheets with a legend', sheetsWithLegend, []], ['ListBoundingBoxCoordinates', 'Bounding boxes of the selection', boundingBoxes, []]];
// ---- registry: [class, label, fn, shortcut codes]
export const COMMANDS = [
  ['SelectByCategoriesInView', 'Select by category (in view)', () => byCategory(true), ['SCV']], ['SelectByCategoriesInDocument', 'Select by category (document)', () => byCategory(false), ['SCD']],
  ['SelectFamilyTypesInView', 'Select family types (in view)', () => byType(true), ['STV']], ['SelectFamilyTypesInDocument', 'Select family types (document)', () => byType(false), ['STD']],
  ['SelectByFamilyTypesInView', 'Select by family type (in view)', () => byType(true), ['SFV']], ['SelectByFamilyTypesInDocument', 'Select by family type (document)', () => byType(false), ['SFD']],
  ['SelectByAssociatedLevelsInDocument', 'Select by associated level', byLevel, []], ['SelectLevels', 'Levels', levels, []],
  ['SelectAllInViews', 'Select all in chosen views', () => selectInViews(), []], ['SelectAllInViewsAndInGroups', 'Select all in chosen views', () => selectInViews(), []], ['SelectAllInCurrentView', 'Select all in the open view', selectAllInView, []],
  ['SelectViews', 'Select views', () => views('Views'), ['VS']], ['OpenViewInDocument', 'Open view in document', () => views('Open view'), ['VSD', 'WVD']],
  ['SwitchViewInDocument', 'Switch view in document', () => views('Switch view'), ['WWD']], ['SwitchViewByHistoryInDocument', 'Switch view by history', viewsByHistory, ['WRD']],
  ['SaveSelectionSet', 'Save selection as a set', () => saveSelection(window.prompt('Selection set name', '') || ''), []], ['SelectSelectionSets', 'Select selection set', () => selSets('Selection sets'), ['SS']], ['IsolateSelectionSets', 'Isolate selection set', () => selSets('Isolate selection set', 'isolate'), []], ['HideSelectionSets', 'Hide selection set', () => selSets('Hide selection set', 'hide'), []],
  ['SelectViewTemplates', 'View templates', viewTemplates, []], ['SelectSheets', 'Sheets', sheets, []], ['FilterSheets', 'Filter sheets', sheets, []],
];
COMMANDS.push(...BATCH2.filter(b => !COMMANDS.some(c => c[0] === b[0])));
for (const b of BATCH2) for (const k of b[3]) { const c = COMMANDS.find(x => x[0] === b[0]); if (c && !c[3].includes(k) && !COMMANDS.some(x => x !== c && x[3].includes(k))) c[3].push(k); }
COMMANDS.push(...BATCH3.filter(b => !COMMANDS.some(c => c[0] === b[0])));
COMMANDS.push(...BATCH4.filter(b => !COMMANDS.some(c => c[0] === b[0])));
for (const [a, b] of ALIASES) { const src = b && COMMANDS.find(c => c[0] === b); if (src && !COMMANDS.some(c => c[0] === a)) COMMANDS.push([a, src[1] + ' (single model)', src[2], []]); }
const exec = c => { curCmd = c[0]; try { const r = c[2](); if (r && r.catch) r.catch(e => { console.warn(c[0], e); say(c[0] + ': ' + (e.message || e), true); }); } catch (e) { console.warn(c[0], e); say(c[0] + ': ' + e.message, true); } };
export const byClassName = Object.fromEntries(COMMANDS.map(c => [c[0].toLowerCase(), c]));
export const byCode = Object.fromEntries(COMMANDS.flatMap(c => c[3].map(k => [k.toLowerCase(), c])));
// command line (document-level capture keydown, like recent.js): `<class or shortcut>` + Enter; RBCMDS lists them
document.addEventListener('keydown', ev => {
  if (ev.key !== 'Enter' || !ev.target || ev.target.id !== 'cmdIn') return;
  const w = ev.target.value.trim().split(/\s+/)[0].toLowerCase(); if (!w) return;
  if (w === 'rbcmds') { ev.stopImmediatePropagation(); ev.preventDefault(); ev.target.value = ''; openGrid({title: 'revit-ballet commands', closeOnRun: true, rows: COMMANDS.map(c => ({Command: c[0], Shortcut: c[3].join(' '), Description: c[1]})), columns: ['Command', 'Shortcut', 'Description'], multi: false, onRun: rs => { const c = byClassName[rs[0].Command.toLowerCase()]; c && exec(c); }}); return; }
  const c = byClassName[w] || byCode[w]; if (!c) return;
  ev.stopImmediatePropagation(); ev.preventDefault(); ev.target.value = ''; exec(c);
}, true);
// shortcuts.js IMPL (keyboard shortcut table): add ours without editing that file
(function reg(n) { const T = window.__rbShortcuts; if (!T) return n < 20 && setTimeout(() => reg(n + 1), 250); for (const c of COMMANDS) for (const k of c[3]) if (!T.IMPL[k]) T.IMPL[k] = () => exec(c); })(0);
window.__rbcommands = {COMMANDS, hist};
