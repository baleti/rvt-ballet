// Camera near/far follow the camera (ui-199): app.js sets them once when the view is framed, so after zooming / panning (and in the 2 deg "orthographic" look, where the camera sits far back)
// the model got sliced by a stale near plane. Here near/far are recomputed from the camera's distance to the model's bounding sphere on every camera change.
const S = window.S, camera = window.__camera, controls = window.__controls;
let sphere = null;
function measure() {
  const world = window.__world; if (!world) return; world.updateMatrixWorld(true);
  let n = 0, lo = [1e18, 1e18, 1e18], hi = [-1e18, -1e18, -1e18]; const V = camera.position.constructor;
  world.traverse(o => {
    if (!o.isMesh && !o.isLine) return; const g = o.geometry; if (!g) return; if (!g.boundingBox) g.computeBoundingBox(); const b = g.boundingBox; if (!b || b.isEmpty()) return;
    for (const x of [b.min.x, b.max.x]) for (const y of [b.min.y, b.max.y]) for (const z of [b.min.z, b.max.z]) { const p = new V(x, y, z).applyMatrix4(o.matrixWorld); lo = [Math.min(lo[0], p.x), Math.min(lo[1], p.y), Math.min(lo[2], p.z)]; hi = [Math.max(hi[0], p.x), Math.max(hi[1], p.y), Math.max(hi[2], p.z)]; n++; }
  });
  if (!n) { sphere = null; return; }
  const c = new V((lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, (lo[2] + hi[2]) / 2); sphere = {c, r: Math.max(1, new V(hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]).length() / 2)};
}
function update() {
  if (!sphere) return; const d = camera.position.distanceTo(sphere.c), r = sphere.r * 1.05;
  const far = d + r + 10, near = Math.max(far * 1e-4, 0.01, d - r);
  if (Math.abs(camera.far - far) / far > .01 || Math.abs(camera.near - near) > Math.max(near, .05) * .01) { camera.near = near; camera.far = far; camera.updateProjectionMatrix(); window.__dirty && window.__dirty(); }
}
addEventListener('rvt-model-loaded', () => { measure(); update(); });
if (window.__loaded) { measure(); update(); }
controls.addEventListener('change', update);
