// Simple UI keys (ui-199): Delete / Backspace = delete the selection, Ctrl+A = select all, Ctrl+I = invert selection, Home = fit.
// Delete runs the command-line DELETE where the build has it (the edit commands, remote-host); builds without it hide the selection instead and say so.
const S = window.S, $ = s => document.querySelector(s), run = l => window.__rbCmd && window.__rbCmd(l);
const typing = e => (/INPUT|SELECT|TEXTAREA/.test(e.target.tagName) && !(e.target.id === 'cmdIn' && !e.target.value)) || e.target.isContentEditable;      // an empty command line does not count as typing
addEventListener('keydown', async e => {
  if (typing(e) || !S.meta) return;
  if (e.key === 'Delete' || e.key === 'Backspace') {
    if (!S.sel.size) return; e.preventDefault(); e.stopImmediatePropagation();
    const n = S.sel.size; await run('delete'); const out = $('#cmdOut');
    if (out && /^unknown command/.test(out.textContent)) { await run('hide'); out.textContent = n + ' hidden (no Delete in this build: elements are not removed from the file)'; out.style.color = ''; }
  } else if ((e.ctrlKey || e.metaKey) && !e.shiftKey && !e.altKey && e.key.toLowerCase() === 'a') { e.preventDefault(); e.stopImmediatePropagation(); run('select //class *'); }
  else if ((e.ctrlKey || e.metaKey) && !e.shiftKey && !e.altKey && e.key.toLowerCase() === 'i') {
    e.preventDefault(); e.stopImmediatePropagation();
    const keep = []; const st = window.__winsel.state(); S.meta.elements.forEach((el, i) => { if (!S.sel.has(i) && el[6] !== 'none' && !(st[i * 4] & 9)) keep.push(i); }); window.__winsel.setSelection(keep);
    const o = $('#cmdOut'); if (o) o.textContent = keep.length + ' selected (inverted)';
  } else if (e.key === 'Home' && !e.ctrlKey && !e.altKey) { e.preventDefault(); run('fit'); }
}, true);
