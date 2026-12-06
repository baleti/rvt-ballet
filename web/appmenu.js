// Global menu (ui-199): a visually hidden ARIA menu bar so Hyprland's mod+a picker (~/.config/hypr/scripts/appmenu-atspi.py) can list and activate it through AT-SPI.
// Needs Chromium's accessibility tree: the launcher passes --force-renderer-accessibility (rvtballet/cli.py). Items = the command-line commands (FIT SELECT ISOLATE HIDE SHOWALL FIND OPEN HELP),
// the former toolbar buttons and the usual File/View/Help entries. Commands that need an argument focus the command line with the verb typed in.
import { COMMANDS } from './commands.js';
const $ = s => document.querySelector(s), run = l => window.__rbCmd && window.__rbCmd(l), btn = id => () => $(id) && $(id).click();
const cmd = txt => () => { const i = $('#cmdIn'); i.focus(); i.value = txt; };
const style = id => () => window.vstyle && window.vstyle.set(id);
const panel = sel => () => { const e = $(sel); e.hidden = !e.hidden; window.dispatchEvent(new Event('resize')); };
const nav = v => () => { const s = $('#navSel'); if (s) { s.value = v; s.dispatchEvent(new Event('change')); } };
const shortcuts = () => window.__rbShortcuts && window.__rbShortcuts.dialog();
const closeWin = () => { window.close(); setTimeout(() => { const s = $('#status'); if (s) s.textContent = 'the browser blocks closing this window from a page: close it with your window manager (mod+q)'; }, 300); };
const MENUS = {
  File: [['Open model...  (OPEN, O)', btn('#bModels')], ['Open recent...  (RECENT)', () => window.__recentShow && window.__recentShow()], ['Switch model...', btn('#bModels')], ['Open file by path...  (OPEN path)', cmd('open ')], ['Copy link to this view', btn('#bLink')], ['Close window', closeWin]],
  Edit: [['Undo  (U, Ctrl+Z)', () => window.__undo && window.__undo.undo()], ['Redo  (REDO, Ctrl+Y)', () => window.__undo && window.__undo.redo()], ['Undo tree...  (UT, Ctrl+Shift+U)', () => window.__undoTree && window.__undoTree()]],
  Select: [['Select by category / class / name...  (SELECT)', cmd('select //category ')], ['Select by level...  (SELECT //level)', cmd('select //level ')], ['Select by id...  (SELECT //id)', cmd('select //id ')], ['Select all  (SA)', () => run('select //class *')], ['Select none  (MD)', () => run('select //id !*')], ['Find text...  (FIND, F)', cmd('find ')], ['Search parameters too', btn('#qParams'), '#qParams']],
  View: [['Fit all  (FIT, ZE)', () => run('fit')], ['Top', btn('#bTop')], ['Front', btn('#bFront')], ['Isometric', btn('#bIso')], ['Section...', btn('#bSection'), '#bSection'], ['Measure  (DI)', btn('#bMeasure'), '#bMeasure'],
    ['Perspective / Orthographic', () => window.toggleProjection && window.toggleProjection()], ['Hidden line  (HL)', style('hiddenline')], ['Shaded  (SD)', style('shaded')], ['Consistent colors', style('consistent')], ['Realistic  (RE)', style('realistic')], ['Wireframe  (WF)', style('wireframe')],
    ['Shadows  (SU)', btn('#bShadow'), '#bShadow'], ['Textures', btn('#bTex'), '#bTex'], ['Colour by fidelity', btn('#bFid'), '#bFid'], ['Colour by material', btn('#bMat'), '#bMat'], ['Compare with Revit oracle', btn('#bCmp'), '#bCmp'], ['Annotations panel', btn('#bVC'), '#bVC']],
  Visibility: [['Isolate selection  (ISOLATE, I, HI)', () => run('isolate')], ['Hide selection  (HIDE, H, HH)', () => run('hide')], ['Show all  (SHOWALL, SA, HR)', () => run('showall')]],
  Navigation: [['Revit navigation (middle-drag pan)', nav('revit')], ['Orbit navigation (left-drag orbit)', nav('orbit')]],
  Window: [['Properties panel  (PP)', panel('#side')], ['Project Browser  (BB)', panel('#left')], ['Command line  (/ or :)', cmd('')]],
  'revit-ballet': COMMANDS.map(c => [c[1] + (c[3].length ? '  (' + c[3][0] + ')' : ''), c[2]]),
  Help: [['Command list  (HELP, ?)', () => run('help')], ['Controls overlay  (?)', btn('#bHelp')], ['Revit keyboard shortcuts  (KS)', shortcuts]],
};
const bar = document.createElement('div'); bar.id = 'appmenu'; bar.setAttribute('role', 'menubar'); bar.setAttribute('aria-label', 'RVT Ballet');
const checks = [];
for (const [name, items] of Object.entries(MENUS)) {
  const top = document.createElement('div'); top.setAttribute('role', 'menuitem'); top.setAttribute('aria-haspopup', 'true'); top.setAttribute('aria-label', name); top.textContent = name;
  const menu = document.createElement('div'); menu.setAttribute('role', 'menu');
  for (const [label, fn, chk] of items) {
    const it = document.createElement('div'); it.setAttribute('role', chk ? 'menuitemcheckbox' : 'menuitem'); it.tabIndex = -1; it.textContent = label;
    it.addEventListener('click', e => { e.stopPropagation(); try { fn(); } catch (x) { console.warn('menu ' + label, x); } });
    if (chk) checks.push([it, chk]);
    menu.appendChild(it);
  }
  top.appendChild(menu); bar.appendChild(top);
}
document.body.appendChild(bar);
// File > Open Recent submenu (rebuilt whenever recent.js refreshes the list)
{
  const fileMenu = bar.firstChild.querySelector('[role=menu]'), sub = document.createElement('div'); sub.setAttribute('role', 'menuitem'); sub.setAttribute('aria-haspopup', 'true'); sub.setAttribute('aria-label', 'Open Recent');
  const m = document.createElement('div'); m.setAttribute('role', 'menu'); sub.appendChild(m); fileMenu.insertBefore(sub, fileMenu.children[2]);
  const fill = () => { m.textContent = ''; (window.__recent || []).slice(0, 15).forEach((e, i) => { if (!e.exists) return; const it = document.createElement('div'); it.setAttribute('role', 'menuitem'); it.tabIndex = -1; it.textContent = e.name + '  (' + e.path.replace(/\/[^/]*$/, '').split('/').slice(-2).join('/') + ')'; it.addEventListener('click', ev => { ev.stopPropagation(); window.__recentOpen(e); }); m.appendChild(it); }); };
  addEventListener('recent-changed', fill); fill();
}
const sync = () => checks.forEach(([it, sel]) => { const b = $(sel); if (b) it.setAttribute('aria-checked', String(b.matches('.on, :checked'))); });
sync(); setInterval(sync, 1000);
