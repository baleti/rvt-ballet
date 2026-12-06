// Open Recent (ui-199): the server records every .rvt/.rfa/.rte it opens (rvtballet/recent.py, GET /api/recent). Command line: RECENT (or OPENRECENT) shows the list, RECENT 3 opens entry 3.
// Global menu: File > Open Recent (appmenu.js reads window.__recent). Intercepts the command-line Enter before app.js sees it, so the command block there stays untouched.
const $ = s => document.querySelector(s), esc = s => String(s).replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));
window.__recent = [];
async function refresh() { try { window.__recent = await (await fetch('/api/recent')).json(); } catch (e) {} window.dispatchEvent(new Event('recent-changed')); return window.__recent; }
const ago = t => { const s = Date.now() / 1000 - t; return s < 90 ? 'just now' : s < 5400 ? Math.round(s / 60) + ' min ago' : s < 129600 ? Math.round(s / 3600) + ' h ago' : Math.round(s / 86400) + ' days ago'; };
async function openRecent(e) {
  if (!e.exists) { say(e.name + ' no longer exists: ' + e.path, true); return; }
  const d = $('#recentdlg'); if (d) d.remove();
  say('opening ' + e.name + ' ...'); await window.__rbCmd('open "' + e.path + '"'); setTimeout(refresh, 1500);
}
const say = (t, err) => { const o = $('#cmdOut'); if (o) { o.textContent = t; o.style.color = err ? 'var(--b-error)' : ''; } };
async function show() {
  const list = await refresh(); let d = $('#recentdlg'); if (d) d.remove();
  d = document.createElement('div'); d.id = 'recentdlg';
  d.innerHTML = `<div class="kbox"><b>Open recent</b><button class="kx">×</button><p class="dim">Files rvt-ballet has opened (.rvt .rfa .rte). Click one, or type RECENT n.</p><div class="kbody">${list.length ? '<table class="kv">' + list.map((e, i) => `<tr class="covrow ${e.exists ? '' : 'dim'}" data-i="${i}"><td class="mono">${i + 1}</td><td><b>${esc(e.name)}</b><br><span class="dim">${esc(e.path.replace(/\/[^/]*$/, ''))}</span></td><td class="dim">${e.exists ? ago(e.opened) : 'missing'}</td></tr>`).join('') + '</table>' : '<p class="dim">Nothing opened yet.</p>'}</div></div>`;
  d.onclick = ev => { if (ev.target === d || ev.target.className === 'kx') { d.remove(); return; } const tr = ev.target.closest('tr[data-i]'); if (tr) openRecent(list[+tr.dataset.i]); };
  document.body.appendChild(d);
}
document.addEventListener('keydown', async ev => {
  if (ev.key !== 'Enter' || ev.target.id !== 'cmdIn') return;
  const m = ev.target.value.trim().match(/^(recent|openrecent|rec)(?:\s+(\d+))?$/i); if (!m) return;
  ev.stopImmediatePropagation(); ev.preventDefault(); ev.target.value = '';
  if (m[2]) { const list = await refresh(), e = list[+m[2] - 1]; e ? openRecent(e) : say('no recent entry ' + m[2] + ' (RECENT lists them)', true); } else show();
}, true);
addEventListener('keydown', e => { if (e.key === 'Escape') { const d = $('#recentdlg'); if (d) d.remove(); } });
window.__recentShow = show; window.__recentOpen = openRecent;
refresh(); addEventListener('rvt-model-loaded', () => setTimeout(refresh, 500));
