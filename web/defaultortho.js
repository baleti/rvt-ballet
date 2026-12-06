// Orthographic (parallel) projection by default when a model opens (ui-199). Uses app.js orthoLook (fov 2 deg telephoto, same framing), once per model so a later
// switch to perspective (View menu) is not undone by partial reloads. Toggle: window.toggleProjection() / global menu View > Perspective / Orthographic.
let done = null;
addEventListener('rvt-model-loaded', () => { const id = window.S && window.S.mid; if (done === id) return; done = id; window.orthoLook && window.orthoLook(true); });
window.toggleProjection = () => { const c = window.__camera; window.orthoLook(c.fov > 10); done = window.S.mid; return c.fov > 10 ? 'perspective' : 'orthographic'; };
if (window.__loaded && window.S) { done = window.S.mid; window.orthoLook && window.orthoLook(true); }
