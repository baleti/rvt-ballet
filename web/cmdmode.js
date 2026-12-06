// AutoCAD-style command entry (ui-199): any printable key goes straight to the command line; Space or Enter runs it; Space on an empty line repeats the last command.
// Single-word tokens that are Revit shortcuts (shortcuts.js tables, e.g. SC, SCV, ZE, HH) run as shortcuts (known but missing ones show the "not implemented yet" dialog);
// other tokens go to the normal command line (FIT, HIDE, SELECT ...). Verbs that take arguments (SELECT, FIND, OPEN and their aliases) take a space as a normal character.
// This is why sc<space> and scv<space> can coexist: nothing fires until you terminate the word.
window.__rbCmdMode = true;
const $ = s => document.querySelector(s);
let ALIAS = {z: 'fit', ze: 'fit', f: 'find', sel: 'select', i: 'isolate', h: 'hide', sa: 'showall', o: 'open', '?': 'help'}, last = '';
fetch('/api/aliases').then(r => r.json()).then(a => { ALIAS = a; }).catch(() => {});
const ARG_VERBS = new Set(['select', 'find', 'open']);
const verbOf = t => { t = t.toLowerCase(); return (ALIAS[t] || t).split(' ')[0]; };
const say = t => { const o = $('#cmdOut'); if (o) { o.textContent = t; o.style.color = ''; } };
const inp = () => $('#cmdIn');
const dialogOpen = () => !!($('#kdlg') || $('#recentdlg') || ($('#picker') && !$('#picker').hidden));
function exec(line) {
  line = line.trim(); if (!line) return; last = line;
  const i = inp(); i.value = ''; i.blur();
  const T = line.toUpperCase(), SC = window.__rbShortcuts;
  if (!/\s/.test(line) && SC && SC.has(T)) { say(T + (SC.name(T) ? '  ' + SC.name(T) : '')); SC.fire(T); return; }
  if (/^(undo-?tree|ut)$/i.test(line) && window.__undoTree) { window.__undoTree(); return; }
  if (/^(u|undo)$/i.test(line) && window.__undo) { window.__undo.undo(); return; }
  if (/^(redo)$/i.test(line) && window.__undo) { window.__undo.redo(); return; }
  if (/^(recent|openrecent|rec)$/i.test(line) && window.__recentShow) { window.__recentShow(); return; }
  window.__rbCmd && window.__rbCmd(line);
}
const printable = e => e.key.length === 1 && e.key !== ' ' && e.key !== '/' && e.key !== ':' && e.key !== '?';
document.addEventListener('keydown', e => {
  if (e.ctrlKey || e.altKey || e.metaKey || e.isComposing) return;
  const t = e.target, i = inp(); if (!i || !window.S || !window.S.meta) return;
  if (t === i) {
    if (e.key === ' ' || e.key === 'Enter') {
      const v = i.value.trim();
      if (!v) { e.preventDefault(); e.stopImmediatePropagation(); if (last) exec(last); return; }
      if (e.key === ' ') {
        if (/\s/.test(v) || ARG_VERBS.has(verbOf(v))) return;           // arguments follow: Space is an ordinary character
        e.preventDefault(); e.stopImmediatePropagation(); exec(v); return;
      }
      if (/^(u|undo|redo|undo-?tree|ut)$/i.test(v)) { e.preventDefault(); e.stopImmediatePropagation(); exec(v); return; }
      if (!/\s/.test(v) && window.__rbShortcuts && window.__rbShortcuts.has(v.toUpperCase())) { e.preventDefault(); e.stopImmediatePropagation(); exec(v); return; }
      last = v;                                                          // Enter on anything else: the normal command line handles it
    }
    return;
  }
  if (/INPUT|SELECT|TEXTAREA/.test(t.tagName) || t.isContentEditable || dialogOpen()) return;
  if (e.key === ' ') { e.preventDefault(); e.stopImmediatePropagation(); if (last) exec(last); return; }
  if (printable(e)) { e.preventDefault(); e.stopImmediatePropagation(); i.focus(); i.value += e.key; i.dispatchEvent(new Event('input', {bubbles: true})); }
}, true);
const ph = inp(); if (ph) ph.placeholder = 'type a command, Space or Enter runs it (HELP)   / or : also focus';
// Esc closes the dialogs (not-implemented notice, shortcut list, recent list); with the command line focused Esc still just clears it.
document.addEventListener('keydown', e => {
  if (e.key !== 'Escape') return;
  const d = $('#kdlg') || $('#recentdlg'); if (!d) return;
  d.remove(); e.preventDefault(); e.stopImmediatePropagation(); const i = inp(); if (i) { i.value = ''; i.blur(); }
}, true);
