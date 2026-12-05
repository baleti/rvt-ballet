"""Full sheet: title block + every viewport's view drawing (placed with the viewport transform, clipped to the crop region) -> SVG"""
import os
import numpy as np
from .decode import FT_MM
from .sheet import SheetComposer
from .svg import SVG
from .viewdraw import ViewDrawer
from . import shaded3d
from . import viewsvg


def drawn_kinds():
    """view kinds drawn on sheets; a rendering view shows its own ImageInstance (the saved render: Snowdon Electrical E002 'Parking Garage_Look
    East / West', Revit PDF P/R .741/.180 -> .937/.949 when drawn). RVT_RENDERING_VIEW=0 keeps the old placeholder."""
    return ('plan', 'section', 'drafting', 'legend', '3d', 'graphical_column_schedule') + (('rendering',) if os.environ.get('RVT_RENDERING_VIEW', '1') == '1' else ())


def crop_rect_uv(v):
    """crop region of a view in view coordinates (u0, v0, u1, v1), None when the crop is off"""
    c = v.get('crop') or {}
    if not c.get('crop_active') or not c.get('basis'): return None
    O = np.asarray(v['origin'], float); X = np.asarray(v['right'], float); Y = np.asarray(v['up'], float)
    co = np.asarray(c['origin'], float); B = np.asarray(c['basis'], float); b = c['bounds']
    pts = [co + B[0] * x + B[1] * y for x in (b[0][0], b[0][1]) for y in (b[1][0], b[1][1])]
    uv = np.array([[(p - O) @ X, (p - O) @ Y] for p in pts])
    return uv[:, 0].min(), uv[:, 1].min(), uv[:, 0].max(), uv[:, 1].max()


def datum_ids(d):
    """elements drawn on the datum layer (levels/grids: line + head symbol + head text)"""
    if '_datums' not in d: d['_datums'] = {p.get('elem') for p in d['prims'] if p.get('layer') == 'datum'}
    return d['_datums']


def _touching(prims, rc):
    """ids of the prims whose element (all its prims together) overlaps the rectangle rc = (u0, v0, u1, v1)"""
    import collections
    box = collections.defaultdict(lambda: [1e18, 1e18, -1e18, -1e18])
    def pts(p):
        out = list(p.get('pts') or []) + [q for l in p.get('loops') or [] for q in l] + [q for sg in p.get('segs') or [] for q in sg]
        if p.get('origin') is not None: out.append(p['origin'])
        return out
    for p in prims:
        b = box[p.get('elem')]
        for q in pts(p):
            b[0] = min(b[0], q[0]); b[1] = min(b[1], q[1]); b[2] = max(b[2], q[0]); b[3] = max(b[3], q[1])
    ok = {e for e, b in box.items() if b[0] <= rc[2] and b[2] >= rc[0] and b[1] <= rc[3] and b[3] >= rc[1] or b[0] > b[2]}
    return {id(p) for p in prims if p.get('elem') in ok}


def edge_clamp_on(fn):
    """RVT_EDGE_CLAMP: '1' on, '0' off, 'auto' (default) = files older than RVT_GTEXT_CELL_MINYEAR (2022), whose Revit export is an image (SVG.edge_clamp)"""
    v = os.environ.get('RVT_EDGE_CLAMP', 'auto')
    if v != 'auto': return v == '1'
    from .gcsched import file_year
    y = file_year(fn) if fn else None
    return y is not None and y < int(os.environ.get('RVT_GTEXT_CELL_MINYEAR', '2022'))


def sheet_svg(dec, sheet_id, doc=None, drawer=None, log=print):
    sc = SheetComposer(dec, doc)
    doc = sc.doc
    vd = drawer or ViewDrawer(dec, doc)
    dr = sc.compose(sheet_id)
    s = SVG(dr['extent'], sc.sty)
    if edge_clamp_on(getattr(getattr(dec, 'f', None), 'fn', None)): s.edge_clamp()
    for p in dr['prims']: s.prim(p)
    # elements owned by the sheet itself (text notes, detail lines, symbols, masking regions): Revit prints them OVER the viewports
    # (2020 rme_basic E101: the 1.4 mm sheet detail lines of the power riser diagram run across the riser views; drawn first they
    # vanished under the views' fills). RVT_SHEET_OWN_ON_TOP=0: the old order (before the viewports)
    def _own():
        try:
            own = vd.draw(sheet_id, skip_classes={'Viewport', 'GCSViewport', 'ScheduleInstance'}, skip_cats={-2000280})
            for e in viewsvg.body(own['prims'], 1, lambda u, w: s.P((u, w))): s.raw(e)
        except Exception as ex: log('sheet-owned elements failed: %r' % ex)
    own_top = os.environ.get('RVT_SHEET_OWN_ON_TOP', '1') == '1'
    if not own_top: _own()
    for k, item in enumerate(dr['viewports']):
        vp = item['vp']; v = doc['views'].get(vp['view'])
        if v['kind'] not in drawn_kinds():
            o = vp['offset']; s.text({'text': '[%s view not drawn yet: %s]' % (v['kind'], v['name']), 'origin': [o[0], o[1], 0], 'size': 2.5 / FT_MM}); continue
        if v['kind'] == '3d' and (v.get('crop') or {}).get('proj_method') == 2 and not (vp.get('scale') or 0) and (shaded3d.is_shaded(v) or shaded3d.has_sky(vd, v)):
            # perspective 3D: shaded image placed in the viewport (size = crop tangents x D ft, image centre = viewport offset + D x crop centre
            # tangents; D is the view's own DBView3d.m_scale: Commercial Cover Sheet 15.366, Section Perspective 10.163, Residential Front Yard 11.613,
            # all matching Revit's sheet exports - an earlier empirical constant 11.6 came from the Front Yard export alone)
            try:
                import base64
                img = None; ext_ = False
                try:                              # an externally rendered image of this view (the viewer's textured / realistic render, tools/install_vp_png.py) replaces our software shading
                    from .cache import file_hash, ROOT
                    pf_ = os.path.join(ROOT, 'vp3d', file_hash(dec.f.fn), '%d.png' % v['id'])
                    if os.path.isfile(pf_) and os.environ.get('RVT_VP_PNG', '1') == '1': img = (open(pf_, 'rb').read(), 0, 0); ext_ = True
                except Exception: img = None
                if img is None: img = shaded3d.view_image(vd, v['id'], 1400)
                if img:
                    c = v['crop']; b = c['bounds']; D = v.get('persp_scale') or 11.6
                    w = (b[0][0] - b[0][1]) * D; h = (b[1][0] - b[1][1]) * D
                    cx = vp['offset'][0] + (b[0][0] + b[0][1]) / 2 * D; cy = vp['offset'][1] + (b[1][0] + b[1][1]) / 2 * D
                    a = s.P((cx - w / 2, cy + h / 2))
                    s.raw('<image x="%.3f" y="%.3f" width="%.3f" height="%.3f" href="data:image/png;base64,%s" preserveAspectRatio="none"/>' % (a[0], a[1], w * FT_MM, h * FT_MM, base64.b64encode(img[0]).decode()))
                    if not ext_ and ((v.get('display') or {}).get('m_model') or {}).get('m_edges'):          # 'show edges': thin dark lines over the shaded image
                        try:
                            res = shaded3d.persp_lines(vd, v['id'])
                            if res and res[1]:
                                segs, crop = res; F = (v.get('persp_scale') or 11.6) * (c.get('proj_dist') or 0.1)
                                ox, oy = vp['offset'][0], vp['offset'][1]
                                a2 = s.P((ox + crop[0] * F, oy + crop[3] * F)); b2 = s.P((ox + crop[2] * F, oy + crop[1] * F))
                                s.raw('<clipPath id="pe%d"><rect x="%.3f" y="%.3f" width="%.3f" height="%.3f"/></clipPath>' % (k, a2[0], a2[1], b2[0] - a2[0], b2[1] - a2[1]))
                                parts = []
                                for p0, p1, w in segs:
                                    q0 = s.P((ox + p0[0] * F, oy + p0[1] * F)); q1 = s.P((ox + p1[0] * F, oy + p1[1] * F))
                                    parts.append('M%.3f %.3f L%.3f %.3f' % (q0[0], q0[1], q1[0], q1[1]))
                                if parts: s.raw('<path d="%s" fill="none" stroke="#202020" stroke-width="0.12" stroke-linecap="round" clip-path="url(#pe%d)"/>' % (' '.join(parts), k))
                        except Exception as ex: log('3d edges %s failed: %r' % (v['id'], ex))
                    for p in item.get('title') or []: s.prim(p)
                    continue
            except Exception as ex: log('3d view %s failed: %r' % (v['id'], ex))
        if v['kind'] == '3d' and (v.get('crop') or {}).get('proj_method') == 2 and not (vp.get('scale') or 0) and not shaded3d.is_shaded(v) and not shaded3d.has_sky(vd, v):
            # perspective hidden-line 3D (a section perspective): visible edges projected through the camera, placed like the shaded image above
            try:
                res = shaded3d.persp_lines(vd, v['id'])
                if res and res[1]:
                    segs, crop = res; D = (v.get('persp_scale') or 11.6) * ((v.get('crop') or {}).get('proj_dist') or 0.1); ox, oy = vp['offset'][0], vp['offset'][1]       # tangents -> sheet feet: bounds (= tangent x proj_dist) x m_scale
                    a = s.P((ox + crop[0] * D, oy + crop[3] * D)); bq = s.P((ox + crop[2] * D, oy + crop[1] * D))
                    s.raw('<clipPath id="pv%d"><rect x="%.3f" y="%.3f" width="%.3f" height="%.3f"/></clipPath>' % (k, a[0], a[1], bq[0] - a[0], bq[1] - a[1]))
                    by_w = {}
                    for p0, p1, w in segs:
                        q0 = s.P((ox + p0[0] * D, oy + p0[1] * D)); q1 = s.P((ox + p1[0] * D, oy + p1[1] * D))
                        by_w.setdefault(round(w, 3), []).append('M%.3f %.3f L%.3f %.3f' % (q0[0], q0[1], q1[0], q1[1]))
                    for w, parts in by_w.items():
                        s.raw('<path d="%s" fill="none" stroke="#000" stroke-width="%.3f" stroke-linecap="round" clip-path="url(#pv%d)"/>' % (' '.join(parts), w, k))
                    for p in item.get('title') or []: s.prim(p)
                    continue
            except Exception as ex: log('3d view %s failed: %r' % (v['id'], ex))
        try: d = vd.draw(v['id'])
        except Exception as ex:
            log('view %s failed: %r' % (v['id'], ex))
            for p in item.get('title') or []: s.prim(p)
            continue
        if v['kind'] == 'graphical_column_schedule' and vp.get('rows') and os.environ.get('RVT_GCS_SEGMENT', '1') == '1':
            from .gcsched import segment, file_year
            if not hasattr(vd, '_file_year'): vd._file_year = file_year(getattr(vd.f, 'fn', None) or '')
            d = dict(d, prims=segment(d['prims'], vp['rows'], vd._file_year))
        f = vp['scale'] or 1.0 / (v.get('scale') or 100)
        ox, oy = vp['offset'][0], vp['offset'][1]
        tx = lambda u, w: s.P((ox + u * f, oy + w * f))
        cr = crop_rect_uv(v)
        clip = clip2 = clip3 = clipd = ''
        if cr:
            a = tx(cr[0], cr[3]); b = tx(cr[2], cr[1])
            s.raw('<clipPath id="vp%d"><rect x="%.3f" y="%.3f" width="%.3f" height="%.3f"/></clipPath>' % (k, a[0], a[1], b[0] - a[0], b[1] - a[1]))
            # datums (levels, grids) and their heads extend past the crop region (Revit: drawn to their extents, heads outside the crop)
            g = 70.0
            s.raw('<clipPath id="vpd%d"><rect x="%.3f" y="%.3f" width="%.3f" height="%.3f"/></clipPath>' % (k, a[0] - g, a[1] - g, b[0] - a[0] + 2 * g, b[1] - a[1] + 2 * g))
            clip = ' clip-path="url(#vp%d)"' % k; clip2 = ' clip-path="url(#vpd%d)"' % k
            clipd = clip2
            if os.environ.get('RVT_DATUM_NOCLIP', '1') == '1': clip2 = ''        # Revit does not clip datums at the viewport (2022 rme E101 riser elevations: level heads 140 mm right of the crop; Snowdon Electrical grid heads of overlapping views both print)
            # annotations (tags, dimensions, notes, legends) are clipped to the annotation crop (crop + offsets x scale), not to the model crop
            from .datums import Datums
            ar = Datums.annotation_rect(v, v.get('scale') or 100)
            if ar:
                a2 = tx(ar[0], ar[3]); b2 = tx(ar[2], ar[1])
                s.raw('<clipPath id="vpa%d"><rect x="%.3f" y="%.3f" width="%.3f" height="%.3f"/></clipPath>' % (k, a2[0], a2[1], b2[0] - a2[0], b2[1] - a2[1]))
                clip3 = ' clip-path="url(#vpa%d)"' % k
                if not clip2 and (v.get('crop') or {}).get('annotation_crop_active') and os.environ.get('RVT_DATUM_ANNOCLIP', '0') == '1': clip2 = clip3      # datums stop at an active annotation crop (2021 Arch Link A2 sections: Revit hides the Roof / Parapet heads past it; E101 risers have it off and print heads outside)
        sc = v.get('scale') or 100
        if v['kind'] == 'plan' and cr and shaded3d.is_shaded_plan(v) and os.environ.get('RVT_SHADED_PLAN', '1') == '1':
            try:                                                            # surfaces filled with their material colours under the linework
                import base64
                img = shaded3d.plan_image(vd, v['id'], 2400)
                if img:
                    a = tx(cr[0], cr[3]); b = tx(cr[2], cr[1])
                    s.raw('<g data-view="%s" data-shaded="1"%s><image x="%.3f" y="%.3f" width="%.3f" height="%.3f" href="data:image/png;base64,%s" preserveAspectRatio="none"/></g>'
                          % (v['id'], clip, a[0], a[1], b[0] - a[0], b[1] - a[1], base64.b64encode(img[0]).decode()))
            except Exception as ex: log('shaded plan %s failed: %r' % (v['id'], ex))
        if v['kind'] == 'section' and cr and shaded3d.is_shaded_section(v) and os.environ.get('RVT_SHADED_SECTION', '1') == '1':
            try:                                                            # surfaces filled with their material colours under the linework
                import base64
                img = shaded3d.section_image(vd, v['id'], 2400)
                if img:
                    a = tx(cr[0], cr[3]); b = tx(cr[2], cr[1])
                    s.raw('<g data-view="%s" data-shaded="1"%s><image x="%.3f" y="%.3f" width="%.3f" height="%.3f" href="data:image/png;base64,%s" preserveAspectRatio="none"/></g>'
                          % (v['id'], clip, a[0], a[1], b[0] - a[0], b[1] - a[1], base64.b64encode(img[0]).decode()))
            except Exception as ex: log('shaded section %s failed: %r' % (v['id'], ex))
        if v['kind'] == '3d' and (v.get('crop') or {}).get('proj_method') != 2 and shaded3d.is_shaded(v) and os.environ.get('RVT_SHADED_ORTHO3D', '1') == '1':
            try:                                                            # orthographic shaded 3D (isometric details): surfaces filled under the edges
                import base64
                rr = cr
                if rr is None:              # uncropped: the extent of the view's model linework (rme_basic M601 isometric)
                    import numpy as _np
                    pts_ = [q for p in d['prims'] if p.get('layer') in viewsvg.MODEL_LAYERS for q in (p.get('pts') or [x for sg in (p.get('segs') or []) for x in sg])]
                    if pts_: P_ = _np.asarray([q[:2] for q in pts_], float); rr = (P_[:, 0].min(), P_[:, 1].min(), P_[:, 0].max(), P_[:, 1].max())
                img = shaded3d.ortho3d_image(vd, v['id'], 2400, rect=None if cr else rr) if rr else None
                if img:
                    a = tx(rr[0], rr[3]); b = tx(rr[2], rr[1])
                    s.raw('<g data-view="%s" data-shaded="1"%s><image x="%.3f" y="%.3f" width="%.3f" height="%.3f" href="data:image/png;base64,%s" preserveAspectRatio="none"/></g>'
                          % (v['id'], clip, a[0], a[1], b[0] - a[0], b[1] - a[1], base64.b64encode(img[0]).decode()))
            except Exception as ex: log('shaded ortho 3d %s failed: %r' % (v['id'], ex))
        s.raw('<g data-view="%s"%s>' % (v['id'], clip))
        rest = [p for p in d['prims'] if p.get('elem') not in datum_ids(d)]
        if clip3:
            for e in viewsvg.body([p for p in rest if p.get('layer') in viewsvg.MODEL_LAYERS or p.get('layer') in ('room_fill', 'mask')], sc, tx): s.raw(e)
            s.raw('</g>')
            # annotation elements are shown whole when they touch the annotation crop region (Commercial colour legend sticks out past the crop), else dropped
            ann = [p for p in rest if not (p.get('layer') in viewsvg.MODEL_LAYERS or p.get('layer') in ('room_fill', 'mask'))]
            keep = _touching(ann, ar)
            s.raw('<g data-view="%s" data-annotations="1">' % v['id'])
            for e in viewsvg.body([p for p in ann if id(p) in keep], sc, tx): s.raw(e)
            s.raw('</g>')
        else:
            for e in viewsvg.body(rest, sc, tx): s.raw(e)
            s.raw('</g>')
        dp = [p for p in d['prims'] if p.get('elem') in datum_ids(d)]
        if dp and clipd and not clip2 and os.environ.get('RVT_DATUM_CLIP3D', '1') == '1':
            # levels with per-view 2D ends print where they are stored, even far outside the crop (2022 rme E101 risers); levels on their
            # 3D extents stop near the crop as before (2021 Arch Link A2 / Technical school A2: Revit hides Roof / Parapet heads there)
            d3 = [p for p in dp if p.get('datum3d')]; dp = [p for p in dp if not p.get('datum3d')]
            if d3:
                s.raw('<g data-view="%s" data-datums="1" data-datums3d="1"%s>' % (v['id'], clipd))
                for e in viewsvg.body(d3, sc, tx): s.raw(e)
                s.raw('</g>')
        if dp:
            s.raw('<g data-view="%s" data-datums="1"%s>' % (v['id'], clip2))
            for e in viewsvg.body(dp, sc, tx): s.raw(e)
            s.raw('</g>')
        for p in item.get('title') or []: s.prim(p)         # viewport titles are drawn over the view's own (white) masks (Residential A-2 detail 5)
        log('  %s %-30s %d prims %s' % (v['id'], v['name'], len(d['prims']), d['stats'].get('seconds')))
    if own_top: _own()
    return s.tostring()
