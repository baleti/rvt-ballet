// Window / crossing drag selection (ui-199), AutoCAD / Rhino style: drag left to right = window (elements fully inside the rectangle),
// drag right to left = crossing (elements touching the rectangle). Ctrl or Shift adds to the selection. Only in Revit navigation mode
// (left button is free there); Esc cancels. Triangle batches only: line-only elements (e.g. detail lines) are not hit yet.
const S = window.S, canvas = document.getElementById('gl'), H = window.__winsel;
const camera = window.__camera; let world = null;
let drag = null;
const box = Object.assign(document.createElement('div'), {id: 'winsel', hidden: true}); document.body.appendChild(box);

function revitNav() { const n = document.getElementById('navSel'); return !n || n.value !== 'orbit'; }
function drawBox() {
  const x0 = Math.min(drag.x0, drag.x1), y0 = Math.min(drag.y0, drag.y1);
  Object.assign(box.style, {left: x0 + 'px', top: y0 + 'px', width: Math.abs(drag.x1 - drag.x0) + 'px', height: Math.abs(drag.y1 - drag.y0) + 'px'});
  box.className = drag.x1 >= drag.x0 ? 'win' : 'cross'; box.hidden = false;
}
function segHitsRect(ax, ay, bx, by, r) {       // Liang-Barsky
  let t0 = 0, t1 = 1; const dx = bx - ax, dy = by - ay;
  for (const [p, q] of [[-dx, ax - r.x0], [dx, r.x1 - ax], [-dy, ay - r.y0], [dy, r.y1 - ay]]) {
    if (p === 0) { if (q < 0) return false; } else { const t = q / p; if (p < 0) { if (t > t1) return false; if (t > t0) t0 = t; } else { if (t < t0) return false; if (t < t1) t1 = t; } }
  }
  return true;
}
function inTri(px, py, ax, ay, bx, by, cx, cy) {
  const d1 = (px - bx) * (ay - by) - (ax - bx) * (py - by), d2 = (px - cx) * (by - cy) - (bx - cx) * (py - cy), d3 = (px - ax) * (cy - ay) - (cx - ax) * (py - ay);
  return !((d1 < 0 || d2 < 0 || d3 < 0) && (d1 > 0 || d2 > 0 || d3 > 0));
}
function compute(r, crossing, cr) {
  const ranges = H.ranges(), st = H.state(), ids = []; if (!ranges) return ids;
  world = window.__world; camera.updateMatrixWorld(); camera.updateProjectionMatrix(); world.updateMatrixWorld(true);
  const W = cr.width, Hh = cr.height, VP = camera.projectionMatrix.clone().multiply(camera.matrixWorldInverse);
  const mats = new Map();
  for (const [i, rs] of ranges) {
    if (st[i * 4] & 9) continue;                 // hidden / ghosted-out: not selectable
    let hit = false, ok = true;
    outer: for (const rg of rs) {
      let m = mats.get(rg.mesh); if (!m) { m = VP.clone().multiply(rg.mesh.matrixWorld).elements; mats.set(rg.mesh, m); }
      const pos = rg.mesh.geometry.attributes.position.array, ix = rg.mesh.geometry.index.array;
      const P = k => {                           // screen position of index k, or null behind the camera
        const o = ix[k] * 3, x = pos[o], y = pos[o + 1], z = pos[o + 2];
        const w = m[3] * x + m[7] * y + m[11] * z + m[15]; if (w <= 1e-6) return null;
        return [((m[0] * x + m[4] * y + m[8] * z + m[12]) / w * .5 + .5) * W, (1 - ((m[1] * x + m[5] * y + m[9] * z + m[13]) / w * .5 + .5)) * Hh];
      };
      for (let t = rg.start; t < rg.start + rg.count; t++) {
        const a = P(3 * t), b = P(3 * t + 1), c = P(3 * t + 2);
        if (!crossing) { for (const q of [a, b, c]) if (!q || q[0] < r.x0 || q[0] > r.x1 || q[1] < r.y0 || q[1] > r.y1) { ok = false; break outer; } hit = true; continue; }
        if (!a || !b || !c) { if (![a, b, c].some(q => q && q[0] >= r.x0 && q[0] <= r.x1 && q[1] >= r.y0 && q[1] <= r.y1)) continue; hit = true; break outer; }
        if (Math.max(a[0], b[0], c[0]) < r.x0 || Math.min(a[0], b[0], c[0]) > r.x1 || Math.max(a[1], b[1], c[1]) < r.y0 || Math.min(a[1], b[1], c[1]) > r.y1) continue;
        if (segHitsRect(a[0], a[1], b[0], b[1], r) || segHitsRect(b[0], b[1], c[0], c[1], r) || segHitsRect(c[0], c[1], a[0], a[1], r) || inTri(r.x0, r.y0, a[0], a[1], b[0], b[1], c[0], c[1])) { hit = true; break outer; }
      }
    }
    if (hit && ok) ids.push(i);
  }
  return ids;
}
canvas.addEventListener('pointerdown', e => {
  if (e.button !== 0 || e.altKey || !revitNav() || S.measure) return;
  drag = {x0: e.clientX, y0: e.clientY, x1: e.clientX, y1: e.clientY, on: false, id: e.pointerId};
});
addEventListener('pointermove', e => {
  if (!drag) return; drag.x1 = e.clientX; drag.y1 = e.clientY;
  if (!drag.on && Math.hypot(drag.x1 - drag.x0, drag.y1 - drag.y0) > 4) { drag.on = true; try { canvas.setPointerCapture(drag.id); } catch (_) {} }
  if (drag.on) drawBox();
});
addEventListener('pointerup', e => {
  if (!drag) return; const d = drag; drag = null; box.hidden = true; if (!d.on || e.button !== 0) return;
  const cr = canvas.getBoundingClientRect(), crossing = d.x1 < d.x0;
  const r = {x0: Math.min(d.x0, d.x1) - cr.left, x1: Math.max(d.x0, d.x1) - cr.left, y0: Math.min(d.y0, d.y1) - cr.top, y1: Math.max(d.y0, d.y1) - cr.top};
  const t0 = performance.now(); let ids = compute(r, crossing, cr);
  if (e.ctrlKey || e.shiftKey) ids = [...new Set([...S.sel, ...ids])];
  H.setSelection(ids);
  const st = document.getElementById('status'); if (st) st.textContent = ids.length + ' element' + (ids.length === 1 ? '' : 's') + ' selected by ' + (crossing ? 'crossing' : 'window') + ' (' + Math.round(performance.now() - t0) + ' ms)';
}, true);
addEventListener('keydown', e => { if (e.key === 'Escape' && drag) { drag = null; box.hidden = true; } });
