// Per-view element sets for the revit-ballet "in view" commands (SCV, STV, SelectAllInViews ...).
// Source: the view-control scene of a drawable view (plan / section / elevation / drafting / legend), GET /api/m/{mid}/vc/scene/{vid}: its `elements` table is every element
// that contributes drawing content to that view (model elements as projected / cut linework included), i.e. the Revit "elements visible in this view" set.
// Not available for 3D views, schedules and sheets: callers fall back to "currently visible in the viewer" and say so.
const S = () => window.S;
const sets = new Map(), pend = new Map();      // `${mid}:${vid}` -> Set of element ids ; in-flight promises
const idIndex = {mid: null, map: null};
export const indexOfId = id => { const s = S(); if (idIndex.mid !== s.mid || !idIndex.map) { idIndex.mid = s.mid; idIndex.map = new Map(s.meta.elements.map((e, i) => [e[0], i])); } return idIndex.map.get(id); };
export const drawableKind = v => !!v && /^(plan|section|elevation|drafting|anondrafting|legend|detail|callout|ceiling|floorplan)/i.test(v.kind || '');
const parseIds = txt => { try { return Object.keys(JSON.parse(txt).elements || {}).map(Number); } catch (e) { const out = [], re = /"(\d+)":\{"cls"/g; let m; while ((m = re.exec(txt))) out.push(+m[1]); return out; } };
// resolves to a Set of element ids, or null when the view has no drawing scene (3D etc.); rejects on a server error. onWait(msg) is called while the server is still reading the model.
export function viewElementIds(vid, onWait) {
  const key = S().mid + ':' + vid; if (sets.has(key)) return Promise.resolve(sets.get(key)); if (pend.has(key)) return pend.get(key);
  const p = (async () => {
    for (let n = 0; n < 60; n++) {
      const r = await fetch('/api/m/' + S().mid + '/vc/scene/' + vid), txt = await r.text();
      if (r.status === 503 && /still reading/.test(txt)) { onWait && onWait('waiting for the server to read the model ...'); await new Promise(res => setTimeout(res, 3000)); continue; }
      if (!r.ok) { if (/no drawing|not drawable|unsupported|3d/i.test(txt)) { sets.set(key, null); return null; } throw new Error('view ' + vid + ': ' + (txt.slice(0, 120) || r.status)); }
      const ids = new Set(parseIds(txt)); sets.set(key, ids); return ids;
    }
    throw new Error('server still reading the model, try again later');
  })().finally(() => pend.delete(key));
  pend.set(key, p); return p;
}
// the sheets plug-in's graphics resolution of a view: per-element graphic overrides (`elements`) and the filters applied to it; null when unavailable
const vgs = new Map();
export async function viewGraphics(vid) {
  const key = S().mid + ':' + vid; if (vgs.has(key)) return vgs.get(key);
  try { const r = await fetch('/sheets/api/' + S().mid + '/view/' + vid + '/vg.json?full=1'); const d = r.ok ? JSON.parse(await r.text()) : null; vgs.set(key, d); return d; } catch (e) { return null; }
}
export const clearViewSets = () => { sets.clear(); vgs.clear(); };
