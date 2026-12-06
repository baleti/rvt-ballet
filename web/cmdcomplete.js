// Command-line completion (ui-199): type in #cmdIn and a list opens upward from the command bar with matching commands:
// code / name, short description, Input -> Output types (the Input/Output columns of revit-ballet's InvokeAddinCommand DataGrid), and whether it is implemented.
// Up/Down choose, Tab completes the token, Enter/Space runs what is typed (or the chosen row when you used the arrows), Esc closes.
// Sources: built-ins below, command-index.json (tools/gen_command_index.py, 237 revit-ballet command classes), revit-shortcuts.json (Revit's own shortcuts).
const $ = s => document.querySelector(s);
const BUILTIN = [
  ['FIT', 'Zoom to fit the model', 'Any', 'View', 'ZE ZF'], ['SELECT', 'Select by query: //category Walls //class .. //name .. //level ..', 'Any', 'Element', 'SEL'],
  ['FIND', 'Find elements by text', 'Any', 'Element', 'F'], ['OPEN', 'Open an .rvt/.rfa file', '', 'Model', 'O'], ['RECENT', 'Open a recent file', '', 'Model', 'REC OPENRECENT'],
  ['ISOLATE', 'Isolate the selection', 'Element', '', 'I'], ['HIDE', 'Hide the selection', 'Element', '', 'H'], ['SHOWALL', 'Show everything again', '', '', 'SA'],
  ['UNDO', 'Undo the last step', '', '', 'U'], ['REDO', 'Redo the undone step', '', '', ''], ['UNDO-TREE', 'Show the undo tree panel', '', '', 'UT'], ['HELP', 'List the commands', '', '', '?']];
let ITEMS = null, sel = -1, shown = [], navUsed = false;
const impl = k => { const T = window.__rbShortcuts; return !!(T && T.IMPL && T.IMPL[k.toUpperCase()]) || /^(fit|select|find|open|recent|isolate|hide|showall|undo|redo|undo-tree|help)$/i.test(k); };
async function load() {
  const out = BUILTIN.map(([n, d, i, o, al]) => ({tok: n, alt: al ? al.split(' ') : [], name: n, desc: d, in: i, out: o, builtin: true}));
  try { for (const c of await (await fetch('/command-index.json')).json()) out.push({tok: (c.codes[0] || c.name), alt: c.codes.slice(1).concat(c.codes[0] ? [c.name] : []), name: c.name, desc: c.desc, in: c.in, out: c.out}); } catch (_) {}
  try { const db = await (await fetch('/revit-shortcuts.json')).json(); const have = new Set(out.flatMap(c => [c.tok, ...c.alt].map(x => x.toUpperCase())));
    for (const [k, v] of Object.entries(db)) if (!k.startsWith('_') && !have.has(k.toUpperCase())) out.push({tok: k, alt: [], name: (v && v.name) || k, desc: (v && v.name) || '', in: '', out: '', revit: true}); } catch (_) {}
  ITEMS = out;
}
load();
function score(c, q) {
  const toks = [c.tok, ...c.alt, c.name].map(x => x.toLowerCase());
  if (toks[0] === q) return 0;
  if (toks.some(t => t === q)) return 1;
  if (toks.some(t => t.startsWith(q))) return 2 + (toks[0].startsWith(q) ? 0 : .5);
  const words = c.name.replace(/([a-z0-9])([A-Z])/g, '$1 $2').toLowerCase();
  if (words.split(' ').some(w => w.startsWith(q))) return 4;
  if (q.length > 2 && (words.includes(q) || c.desc.toLowerCase().includes(q))) return 5;
  return -1;
}
function match(q) {
  q = q.toLowerCase(); if (!ITEMS || !q) return [];
  return ITEMS.map(c => [c, score(c, q)]).filter(x => x[1] >= 0).sort((a, b) => ((a[1] <= 2.5 ? impl(a[0].tok) || impl(a[0].name) ? 0 : 1 : 2) - (b[1] <= 2.5 ? impl(b[0].tok) || impl(b[0].name) ? 0 : 1 : 2)) || a[1] - b[1] || (impl(b[0].tok) - impl(a[0].tok)) || a[0].tok.length - b[0].tok.length || a[0].tok.localeCompare(b[0].tok)).slice(0, 60).map(x => x[0]);
}
const esc = s => String(s).replace(/[&<>]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;'}[c]));
function box() {
  let b = $('#cmdcomp'); if (b) return b;
  b = document.createElement('div'); b.id = 'cmdcomp'; b.hidden = true; ($('#cmdbar') || document.body).appendChild(b);
  b.addEventListener('mousedown', e => { e.preventDefault(); const r = e.target.closest('.cc'); if (r) choose(+r.dataset.i, true); });
  return b;
}
function render(q) {
  const b = box(); shown = match(q); sel = -1; navUsed = false;
  if (!shown.length) { b.hidden = true; return; }
  b.innerHTML = shown.map((c, i) => {
    const hl = esc(c.tok), ok = impl(c.tok) || impl(c.name);
    const io = (c.in || c.out) ? `<span class="ccio">${esc(c.in || 'Any')} &rarr; ${esc(c.out || '-')}</span>` : '';
    return `<div class="cc${ok ? '' : ' todo'}" data-i="${i}"><span class="cct">${hl}</span><span class="ccn">${esc(c.desc)}${c.name !== c.tok && !c.builtin && !c.revit ? ' <i>' + esc(c.name) + '</i>' : ''}</span>${io}${ok ? '' : '<span class="ccx">not yet</span>'}</div>`;
  }).join('');
  b.hidden = false;
}
const close = () => { const b = $('#cmdcomp'); if (b) b.hidden = true; sel = -1; navUsed = false; };
function mark() { const b = $('#cmdcomp'); b.querySelectorAll('.cc').forEach((r, i) => r.classList.toggle('on', i === sel)); const r = b.querySelector('.cc.on'); if (r) r.scrollIntoView({block: 'nearest'}); }
function choose(i, run) { const c = shown[i], inp = $('#cmdIn'); if (!c) return; inp.value = c.tok + (run ? '' : ' '); close(); inp.focus(); if (run) inp.dispatchEvent(new KeyboardEvent('keydown', {key: 'Enter', bubbles: true, cancelable: true})); }
// window capture: runs before cmdmode.js's document-level handler
window.addEventListener('keydown', e => {
  const inp = $('#cmdIn'); if (!inp || e.target !== inp) return;
  const b = $('#cmdcomp'), open = b && !b.hidden;
  if (!open) return;
  if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); e.stopImmediatePropagation(); sel = e.key === 'ArrowDown' ? Math.min(shown.length - 1, sel + 1) : Math.max(0, (sel < 0 ? shown.length : sel) - 1); navUsed = true; mark(); }
  else if (e.key === 'Tab') { e.preventDefault(); e.stopImmediatePropagation(); choose(Math.max(0, sel), false); }
  else if (e.key === 'Escape') { e.preventDefault(); e.stopImmediatePropagation(); close(); }
  else if (e.key === 'Enter' && navUsed && sel >= 0) { e.preventDefault(); e.stopImmediatePropagation(); choose(sel, true); }
}, true);
document.addEventListener('input', e => { if (e.target.id !== 'cmdIn') return; const v = e.target.value; if (!v || /\s/.test(v)) close(); else render(v); });
document.addEventListener('focusout', e => { if (e.target.id === 'cmdIn') setTimeout(close, 150); });
