// Visual styles (Revit's Visual Style menu): hiddenline, shaded, consistent, realistic, wireframe. Contract: docs/VSTYLE-API.md (window.vstyle, 'vstylechange').
// Faces: the app's patched material shader reads U.uHL (0 realistic, 1 hidden line = flat white, 2 shaded, 3 consistent colours = headlight shading); this module sets it,
// switches shadows / textures / background and owns the edge overlay: feature + boundary edges of every mesh (welded, dihedral angle > edgeAngle) plus smooth edges that the
// vertex shader keeps only while they are silhouettes (the two adjacent face normals point to different sides of the eye), a faint second pass for occluded edges.
export function initVStyle(ctx) {
  const {THREE, U, world} = ctx;
  const STYLES = [{id: 'hiddenline', label: 'Hidden line'}, {id: 'shaded', label: 'Shaded'}, {id: 'consistent', label: 'Consistent colors'}, {id: 'realistic', label: 'Realistic'}, {id: 'wireframe', label: 'Wireframe'}];
  const DEF = {edgeAngle: 30, silhouettes: true, hiddenLines: 'faint', lineWeight: 1, transparency: true, patterns: true, halftone: true, faceColor: '#ffffff'};
  let init0 = {id: 'hiddenline', opts: {}};      // default for new sessions: ?vs=ID, else the stored user default, else hidden line
  try { const l = JSON.parse(localStorage.getItem('vstyle:default') || 'null'); if (l && l.id) init0 = l; } catch (e) {}
  { const v = new URLSearchParams(location.search).get('vs'); if (v) init0 = {id: v, opts: {}}; }
  if (!STYLES.some(s => s.id === init0.id)) init0 = {id: 'hiddenline', opts: {}};
  const state = {id: init0.id, opts: {...DEF, ...(init0.opts || {})}, edgeGroup: null, building: 0, prevShadows: null, prevTex: null, bg: null};
  const edgeCache = new WeakMap();      // mesh -> {pos, eidx, n1, n2, angle}

  // ---------------------------------------------------------------- edge extraction (welded vertices, open-addressed hash tables)
  function extractEdges(geo, angleDeg) {
    const P = geo.attributes.position, I = geo.index, E = geo.attributes._eidx; if (!P || !I) return null;
    const T = I.count / 3, idx = I.array, pa = P.array, nv = P.count;
    const q = 1000, cap = 1 << Math.ceil(Math.log2(Math.max(16, nv * 2)));      // weld: quantise to 1 mm
    const hx = new Int32Array(cap), hy = new Int32Array(cap), hz = new Int32Array(cap), hid = new Int32Array(cap).fill(-1), wid = new Int32Array(nv); let nw = 0;
    for (let v = 0; v < nv; v++) {
      const x = Math.round(pa[3 * v] * q), y = Math.round(pa[3 * v + 1] * q), z = Math.round(pa[3 * v + 2] * q);
      let h = (Math.imul(x, 73856093) ^ Math.imul(y, 19349663) ^ Math.imul(z, 83492791)) & (cap - 1);
      while (true) { const id = hid[h]; if (id < 0) { hid[h] = nw; hx[h] = x; hy[h] = y; hz[h] = z; wid[v] = nw++; break; } if (hx[h] === x && hy[h] === y && hz[h] === z) { wid[v] = id; break; } h = (h + 1) & (cap - 1); }
    }
    const nn = new Float32Array(3 * T);      // unit face normals
    for (let t = 0; t < T; t++) {
      const a = idx[3 * t] * 3, b = idx[3 * t + 1] * 3, c = idx[3 * t + 2] * 3;
      const ux = pa[b] - pa[a], uy = pa[b + 1] - pa[a + 1], uz = pa[b + 2] - pa[a + 2], vx = pa[c] - pa[a], vy = pa[c + 1] - pa[a + 1], vz = pa[c + 2] - pa[a + 2];
      let x = uy * vz - uz * vy, y = uz * vx - ux * vz, z = ux * vy - uy * vx; const l = Math.hypot(x, y, z) || 1; nn[3 * t] = x / l; nn[3 * t + 1] = y / l; nn[3 * t + 2] = z / l;
    }
    const ec = 1 << Math.ceil(Math.log2(Math.max(16, T * 3 * 1.3))), ea = new Int32Array(ec).fill(-1), eb = new Int32Array(ec), et = new Int32Array(ec), et2 = new Int32Array(ec).fill(-1), en = new Uint8Array(ec), ev = new Int32Array(ec);
    const used = []; 
    for (let t = 0; t < T; t++) for (let k = 0; k < 3; k++) {
      const i0 = 3 * t + k, i1 = 3 * t + (k + 1) % 3; let a = wid[idx[i0]], b = wid[idx[i1]]; if (a === b) continue; if (a > b) { const s = a; a = b; b = s; }
      let h = (Math.imul(a, 73856093) ^ Math.imul(b, 19349663)) & (ec - 1);
      while (true) {
        if (ea[h] < 0) { ea[h] = a; eb[h] = b; et[h] = t; ev[h] = i0 * 2 + (wid[idx[i0]] === a ? 0 : 1); en[h] = 1; used.push(h); break; }
        if (ea[h] === a && eb[h] === b) { if (en[h] === 1) et2[h] = t; if (en[h] < 255) en[h]++; break; }
        h = (h + 1) & (ec - 1);
      }
    }
    const cosT = Math.cos(angleDeg * Math.PI / 180), cosS = Math.cos(1 * Math.PI / 180), pos = [], eid = [], n1 = [], n2 = [];
    for (const h of used) {
      const t1 = et[h], t2 = et2[h]; let mode = 0, ax = 9, ay = 0, az = 0, bx = 0, by = 0, bz = 0;
      if (en[h] === 2) {
        const d = nn[3 * t1] * nn[3 * t2] + nn[3 * t1 + 1] * nn[3 * t2 + 1] + nn[3 * t1 + 2] * nn[3 * t2 + 2];
        if (d < cosT) mode = 1;            // crease: always drawn
        else if (d < cosS) { mode = 2; ax = nn[3 * t1]; ay = nn[3 * t1 + 1]; az = nn[3 * t1 + 2]; bx = nn[3 * t2]; by = nn[3 * t2 + 1]; bz = nn[3 * t2 + 2]; }      // smooth: silhouette candidate
      } else mode = 1;                     // boundary / non-manifold
      if (!mode) continue;
      const i0 = (ev[h] >> 1), ia = idx[i0], ib = idx[(i0 % 3 === 2) ? i0 - 2 : i0 + 1], rev = ev[h] & 1;
      const p = rev ? [ib, ia] : [ia, ib];      // endpoints of the edge as stored (order irrelevant for drawing)
      for (const vi of [ia, ib]) { pos.push(pa[3 * vi], pa[3 * vi + 1], pa[3 * vi + 2]); eid.push(E ? E.array[vi] : 0); n1.push(ax, ay, az); n2.push(bx, by, bz); }
    }
    return {pos: new Float32Array(pos), eidx: new Float32Array(eid), n1: new Float32Array(n1), n2: new Float32Array(n2), angle: angleDeg};
  }

  // ---------------------------------------------------------------- line materials
  function lineMat(faint) {
    const m = new THREE.LineBasicMaterial({color: faint ? 0x7a808a : 0x000000, transparent: faint, opacity: faint ? 0.1 : 1, depthWrite: false});
    ctx.patchLine(m); const base = m.onBeforeCompile;
    m.onBeforeCompile = sh => {
      base(sh);
      sh.vertexShader = 'attribute vec3 aN1; attribute vec3 aN2; uniform float uSil;\n' + sh.vertexShader.replace('#include <project_vertex>', `#include <project_vertex>
        if (aN1.x < 5.) { vec3 wp = (modelMatrix*vec4(transformed,1.)).xyz; vec3 ev = cameraPosition - wp; mat3 nm = mat3(modelMatrix);
          if (uSil < .5 || dot(nm*aN1, ev) * dot(nm*aN2, ev) > 0.) gl_Position = vec4(2., 2., 2., 1.); }`);
      sh.uniforms.uSil = silU;
    };
    if (faint) { m.depthFunc = THREE.GreaterDepth; m.depthTest = true; }
    m.customProgramCacheKey = () => 'rvtedge1' + (faint ? 'f' : 'n');
    return m;
  }
  const silU = {value: 1};
  let matMain = null, matFaint = null;

  function buildEdges(mesh, opts) {
    let d = edgeCache.get(mesh);
    if (!d || d.angle !== opts.edgeAngle) { d = extractEdges(mesh.geometry, opts.edgeAngle); edgeCache.set(mesh, d); }
    return d;
  }
  function makeObj(d, mat, order) {
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(d.pos, 3)); g.setAttribute('_eidx', new THREE.BufferAttribute(d.eidx, 1));
    g.setAttribute('aN1', new THREE.BufferAttribute(d.n1, 3)); g.setAttribute('aN2', new THREE.BufferAttribute(d.n2, 3));
    const o = new THREE.LineSegments(g, mat); o.frustumCulled = false; o.renderOrder = order; o.userData.vsEdge = true; return o;
  }
  async function rebuildEdges(token) {
    if (state.edgeGroup) { state.edgeGroup.traverse(o => o.geometry && o.geometry.dispose()); state.edgeGroup.parent && state.edgeGroup.parent.remove(state.edgeGroup); state.edgeGroup = null; }
    if (!['hiddenline', 'wireframe'].includes(state.id)) return;
    const meshes = []; world.traverse(o => { if (o.isMesh && o.geometry.index && !o.userData.vsEdge) meshes.push(o); });
    const grp = new THREE.Group(); grp.userData.vsEdges = true; grp.name = 'vstyle-edges'; grp.renderOrder = 200;      // group order above the world (100): edges draw after the faces have written depth
     state.edgeGroup = grp; world.parent.add(grp);      // scene child: hidden together with the world by the picking pass via visible flag below
    matMain = matMain || lineMat(false); matFaint = matFaint || lineMat(true);
    const t0 = performance.now(); let last = t0;
    for (const m of meshes) {
      if (token !== state.building) return;
      const d = buildEdges(m, state.opts); if (!d || !d.pos.length) continue;
      if (state.opts.hiddenLines !== 'off' && state.id === 'hiddenline') grp.add(makeObj(d, matFaint, 290));
      grp.add(makeObj(d, matMain, 300));
      if (performance.now() - last > 40) { last = performance.now(); ctx.dirty(); await new Promise(r => setTimeout(r, 0)); }      // keep the page responsive on big models
    }
    state.lastBuildMs = performance.now() - t0; ctx.dirty();
  }

  // ---------------------------------------------------------------- applying a style
  function faceSetup() {
    const hl = state.id === 'hiddenline', wf = state.id === 'wireframe';
    U.uHL.value = hl ? 1 : state.id === 'shaded' ? 2 : state.id === 'consistent' ? 3 : 0;
    U.uFace.value.set(state.opts.faceColor);
    U.uTex.value = state.id === 'realistic' ? 1 : 0;
    world.traverse(o => {
      if (!o.isMesh || o.userData.vsEdge) return; const m = o.material; if (!m) return;
      m.polygonOffset = hl; m.polygonOffsetFactor = 1; m.polygonOffsetUnits = 1;
      if (wf) { m.colorWrite = false; m.depthWrite = false; } else { m.colorWrite = true; m.depthWrite = !m.transparent; }
      m.needsUpdate = true;
    });
    const bt = document.getElementById('bTex'); if (bt) bt.classList.toggle('on', !!U.uTex.value);
  }
  function set(id, opts, quiet) {
    if (!STYLES.some(s => s.id === id)) throw new Error('unknown style ' + id);
    const prev = quiet ? 'realistic' : state.id; state.id = id; state.opts = {...DEF, ...(opts || {})}; if (silU) silU.value = state.opts.silhouettes ? 1 : 0;
    if (id !== 'realistic' && ctx.shadowsOn()) { state.prevShadows = true; ctx.setShadows(false); }
    else if (id === 'realistic' && prev !== 'realistic' && state.prevShadows) { ctx.setShadows(true); state.prevShadows = null; }
    const sc = ctx.scene; if (state.bg === null) state.bg = sc.background;
    sc.background = id === 'hiddenline' || id === 'wireframe' ? new THREE.Color(0xffffff) : state.bg;
    faceSetup(); const token = ++state.building; rebuildEdges(token); ctx.dirty();
    if (!quiet) window.dispatchEvent(new CustomEvent('vstylechange', {detail: {id: state.id, opts: {...state.opts}}}));
  }
  const api = {
    defaultId: 'hiddenline', list: () => STYLES.map(s => ({...s})), get: () => ({id: state.id, opts: {...state.opts}}), set,
    modelLoaded() { set(state.id, state.opts, true); },
    _state: state,
  };
  Object.defineProperty(api, 'defaultId', {value: 'hiddenline', writable: false});
  window.vstyle = api;
  return api;
}
