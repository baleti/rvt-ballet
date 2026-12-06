// Select levels by clicking their dashed datum lines or their labels in the 3D view (ui-199). Level elements carry no geometry, so the GPU id-pick never saw them.
// A click within 6 px of a visible level line (or inside its label) selects that Level element (Properties shows it); Ctrl/Shift adds. Runs before the normal click handler.
const S = window.S, canvas = document.getElementById('gl'), camera = window.__camera;
let down = null;
canvas.addEventListener('pointerdown', e => { down = {x: e.clientX, y: e.clientY}; }, true);
function dseg(px, py, ax, ay, bx, by) { const dx = bx - ax, dy = by - ay, L = dx * dx + dy * dy, t = L ? Math.max(0, Math.min(1, ((px - ax) * dx + (py - ay) * dy) / L)) : 0; return Math.hypot(px - ax - t * dx, py - ay - t * dy); }
function levelAt(cx, cy) {
  const lv = S.meta && S.meta.levels; if (!lv || !S.lvlGroup || !S.lvlGroup.visible) return -1;
  const r = canvas.getBoundingClientRect(), H = window.__hl, W = r.width, Hh = r.height; camera.updateMatrixWorld();
  const scr = v => { const p = v.clone().project(camera); return p.z > 1 ? null : [(p.x * .5 + .5) * W + r.left, (1 - (p.y * .5 + .5)) * Hh + r.top]; };
  const near = (a, b) => { const A = scr(a), B = scr(b); return A && B && dseg(cx, cy, A[0], A[1], B[0], B[1]) <= 6; };
  const lbls = (window.__lbls || []).filter(q => q.d.classList.contains('lvl'));
  let best = -1, bd = 1e9;
  if (H && H.lvlL && H.datums) {                                    // hidden line / Revit-style L arms
    const ids = lv.filter(l => H.datums.levels[String(l.id)]).map(l => l.id);
    H.lvlL.forEach((g, k) => {
      let hit = g.E.some((l, j) => l.visible && near(g.C[j], g.C[(j + 1) % 4]));
      const d = g.lbl && g.lbl.d.getBoundingClientRect(); if (d && cx >= d.left - 3 && cx <= d.right + 3 && cy >= d.top - 3 && cy <= d.bottom + 3) hit = true;
      if (hit) { const A = scr(g.C[0]); const dist = A ? Math.abs(A[1] - cy) : 0; if (dist < bd) { bd = dist; best = ids[k]; } }
    });
  } else {                                                          // plain level rectangles
    S.lvlGroup.children.filter(o => o.isLineLoop).forEach((o, k) => {
      const p = o.geometry.attributes.position, V = [...Array(4).keys()].map(i => new camera.position.constructor().fromBufferAttribute(p, i).add(o.position));
      if (V.some((v, j) => near(v, V[(j + 1) % 4])) && lv[k]) { best = lv[k].id; }
    });
  }
  if (best < 0) lbls.forEach((q, k) => { const d = q.d.getBoundingClientRect(); if (lv[k] && cx >= d.left - 3 && cx <= d.right + 3 && cy >= d.top - 3 && cy <= d.bottom + 3) best = lv[k].id; });
  return best;
}
addEventListener('pointerup', e => {
  if (!down || e.button !== 0 || e.target !== canvas || S.measure) { down = null; return; }
  const d = down; down = null; if (Math.hypot(e.clientX - d.x, e.clientY - d.y) > 4) return;
  const id = levelAt(e.clientX, e.clientY); if (id < 0) return;
  const i = S.meta.elements.findIndex(x => x[0] === id); if (i < 0) return;
  e.stopImmediatePropagation();
  const H = window.__winsel; H.setSelection(e.ctrlKey || e.shiftKey ? [...new Set([...S.sel, i])] : [i]);
  const st = document.getElementById('status'); if (st) st.textContent = 'level selected: ' + S.meta.elements[i][3];
}, true);
