// Revit keyboard shortcuts (ui-199). Source of truth: revit-ballet installer/KeyboardShortcuts (2026 defaults + custom), flattened into revit-shortcuts.json.
// Typed like Revit: letters without Enter, fires as soon as the sequence is unambiguous (or after 700 ms if it is also a prefix of a longer one).
// Implemented shortcuts run below; every other known Revit shortcut shows a "not implemented yet" dialog. KS lists all of them.
const $ = s => document.querySelector(s), run = l => window.__rbCmd && window.__rbCmd(l), click = id => () => $(id).click();
const style = id => () => window.vstyle && window.vstyle.set(id);
const toggle = sel => () => { const e = $(sel); e.hidden = !e.hidden; window.dispatchEvent(new Event('resize')); };
const focusCmd = txt => () => { const i = $('#cmdIn'); i.focus(); i.value = txt; };
const fit = () => run('fit'), selAll = () => run('select //class *'), selNone = () => run('select //id !*');
const IMPL = {
  ZE: fit, ZF: fit, ZX: fit, ZA: fit, Fn3: () => $('#vhome') && $('#vhome').click(),
  HH: () => run('hide'), EH: () => run('hide'), HI: () => run('isolate'), HR: () => run('showall'), EU: () => run('showall'), VU: () => run('showall'),
  SA: selAll, SSD: selAll, SSV: selAll, SV: selAll, MD: selNone, ID: focusCmd('select //id '), FF: focusCmd('find '),
  WF: style('wireframe'), HL: style('hiddenline'), SD: style('shaded'), RE: style('realistic'),
  SU: click('#bShadow'), DI: click('#bMeasure'),
  PP: toggle('#side'), VP: toggle('#side'), BB: toggle('#left'), KS: () => dialog(),
};
let DB = {};
fetch('/revit-shortcuts.json').then(r => r.json()).then(j => { DB = j; }).catch(() => {});
const tip = Object.assign(document.createElement('div'), {id: 'kbuf', hidden: true}); document.body.appendChild(tip);
function dialog(title, rows, note) {
  let d = $('#kdlg'); if (d) d.remove();
  d = document.createElement('div'); d.id = 'kdlg';
  const esc = s => String(s).replace(/[&<>]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;'}[c]));
  if (!title) {
    title = 'Revit keyboard shortcuts'; note = 'Implemented in rvt-ballet are marked with a tick; all others show a "not implemented yet" notice.';
    rows = Object.keys(DB).filter(k => !k.includes('+')).sort().map(k => [k, DB[k].name, IMPL[k] ? '✓' : '']);
  }
  d.innerHTML = `<div class="kbox"><b>${esc(title)}</b><button class="kx">×</button>${note ? `<p class="dim">${esc(note)}</p>` : ''}<div class="kbody">${rows ? '<table class="kv">' + rows.map(r => `<tr><td class="mono">${esc(r[0])}</td><td>${esc(r[1])}</td><td>${r[2] || ''}</td></tr>`).join('') + '</table>' : ''}</div></div>`;
  d.onclick = e => { if (e.target === d || e.target.className === 'kx') d.remove(); };
  document.body.appendChild(d);
}
let buf = '', timer = 0, hide = 0;
const show = () => { clearTimeout(hide); tip.textContent = buf; tip.hidden = !buf; hide = setTimeout(() => { tip.hidden = true; }, 1200); };
function fire(k) {
  buf = ''; clearTimeout(timer); tip.hidden = true;
  if (IMPL[k]) { try { IMPL[k](); } catch (e) { console.warn('shortcut ' + k, e); } return; }
  const e = DB[k]; dialog('Not implemented yet', [[k, e ? e.name : '?']], 'The Revit shortcut ' + k + ' exists in Revit' + (e && e.src === 'custom' ? ' (custom)' : '') + ' but rvt-ballet does not have this command yet.');
}
const keys = () => Object.keys(DB).concat(Object.keys(IMPL)).filter(k => !k.includes('+') && !k.includes('/'));    // '/' and ':' stay free: they focus the command line
addEventListener('keydown', e => {
  if (window.__rbCmdMode) return;      // cmdmode.js (AutoCAD style: keys go to the command line, Space/Enter runs) replaces the auto-firing typed sequences
  if (/INPUT|SELECT|TEXTAREA/.test(e.target.tagName) || e.ctrlKey || e.altKey || e.metaKey) return;
  if (e.key === 'Escape') { buf = ''; tip.hidden = true; const d = $('#kdlg'); if (d) d.remove(); return; }
  let k = e.key.length === 1 && /[a-z0-9`\[\]]/i.test(e.key) ? e.key.toUpperCase() : /^F\d+$/.test(e.key) ? 'Fn' + e.key.slice(1) : null;
  if (!k) return;
  e.stopImmediatePropagation(); e.preventDefault();       // Revit has no single-key shortcuts: the old F/H/I/M/L/O keys are replaced by the sequences
  const all = keys(); let t = buf + k;
  if (!all.some(x => x.startsWith(t))) { t = k; if (!all.some(x => x.startsWith(t))) { buf = ''; return; } }
  buf = t; clearTimeout(timer); show();
  const longer = all.some(x => x !== buf && x.startsWith(buf));
  if (all.includes(buf)) { if (!longer) fire(buf); else { const b = buf; timer = setTimeout(() => fire(b), 700); } }
}, true);
window.__rbShortcuts = {IMPL, dialog, fire, has: k => k in IMPL || k in DB, name: k => (DB[k] && DB[k].name) || ''};
