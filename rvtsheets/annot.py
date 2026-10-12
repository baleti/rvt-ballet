"""Stage 5: annotations generated from their records (Revit stores no graphics for them).
Linear dimensions (LinearDimString): references' points (m_refPnts) projected on the dimension line (m_pDimLine origin + direction),
witness lines (gap / extension), tick marks (LeaderStyle of the dimension type), segment texts at m_ArrSegInfo[i].m_origin.
Sizes are paper sizes (feet of paper) x view scale. Defaults where the type does not store a value are Revit's out-of-the-box
type values (?): witness gap 1/16", extension 3/32", tick 3/64" diagonal, text offset 1/32"."""
import math
import numpy as np
from .reader import ob, path, INVALID
from . import units

IN = 1 / 12.0


class Annotations:
    def __init__(self, drawer):
        self.d = drawer; self.f = drawer.f; self.doc = drawer.doc
        self.proj_len = units.length_format(self.f)

    def dimension(self, eid, O, Mv, scale, res):
        r = self.f.rec(eid, 'LinearDimString')
        if not r: return []
        fl = r['fields']
        dl = ob(fl.get('m_pDimLine')) or {}
        if not dl.get('m_origin'): return []
        P = lambda p: ((np.asarray(p, float) - O) @ Mv.T)[:2]
        o = P(dl['m_origin']); d = (Mv @ np.asarray(dl['m_dirVec'], float))[:2]
        if np.linalg.norm(d) < 1e-9: return []
        d /= np.linalg.norm(d); n = np.array([-d[1], d[0]])
        refs = [P(p) for p in fl.get('m_refPnts') or []]
        if len(refs) < 2: return []
        ts = [float((p - o) @ d) for p in refs]
        st = self.doc['text_types']
        typ = self.f.rec(self.f.eid(fl.get('m_styleSymbolId')))
        tf = typ['fields'] if typ else {}
        la = ob(tf.get('m_pLineAndTextAttr')) or {}
        font = self.doc['fonts'].get(self.f.eid(la.get('m_fontId'))) or {}
        size = (font.get('size') or 3 / 32 * IN) * scale
        cat = -2000260
        line = res.line(None, cat, 'proj', eid, annotation=True)
        tickst = res.line(None, self.f.eid(tf.get('m_tickCategoryId')) if tf.get('m_tickCategoryId') is not None else cat, 'proj', eid, annotation=True)
        gap = 1 / 16 * IN * scale; ext = 3 / 32 * IN * scale; tick = 3 / 64 * IN * scale
        lsn = self.f.rec(self.f.eid(tf.get('m_arrowHeadStyleId')))
        if lsn:
            nm = path(lsn['fields'], 'm_symbolInfo', 'm_name') or ''
            import re
            m = re.search(r'(\d+)/(\d+)"', nm)
            if m: tick = int(m.group(1)) / int(m.group(2)) * IN * scale
        out = []
        t0, t1 = min(ts), max(ts)
        out.append({'t': 'line', 'pts': [(o + d * t0).tolist(), (o + d * t1).tolist()], 'style': line, 'elem': eid, 'layer': 'annotation'})
        for p, t in zip(refs, ts):
            q = o + d * t                       # foot on the dimension line
            v = q - p; L = np.linalg.norm(v)
            if L > gap:
                u = v / L
                out.append({'t': 'line', 'pts': [(p + u * gap).tolist(), (q + u * ext).tolist()], 'style': line, 'elem': eid, 'layer': 'annotation'})
            a = (d + n) / math.sqrt(2) * tick / 2
            out.append({'t': 'line', 'pts': [(q - a).tolist(), (q + a).tolist()], 'style': dict(tickst, w=max(tickst['w'], line['w'] * 2)), 'elem': eid, 'layer': 'annotation'})
        # segment texts
        segs = fl.get('m_ArrSegInfo') or []
        order = np.argsort(ts)
        ang = math.atan2(d[1], d[0])
        if ang > math.pi / 2 + 1e-6 or ang <= -math.pi / 2 + 1e-6: d_txt = -d
        else: d_txt = d
        for i, sg in enumerate(segs):
            if i + 1 >= len(ts): break
            val = None
            vals = sg.get('m_values') or []
            if vals and vals[0].get('m_value', -1) >= 0: val = vals[0]['m_value']
            if val is None: val = abs(ts[i + 1] - ts[i])
            txt = units.fmt_length(val, ob(tf.get('m_oLinFormatOptions')) or {}, self.proj_len)
            org = sg.get('m_origin')
            pos = P(org) if org and any(org) else o + d * (ts[i] + ts[i + 1]) / 2
            out.append({'t': 'text', 'text': txt, 'origin': (pos + np.array([-d_txt[1], d_txt[0]]) * size * 0.3).tolist(), 'x': d_txt.tolist(), 'size': size,
                        'font': font.get('name') or 'Arial', 'halign': 1, 'valign': 2, 'anchor': True, 'elem': eid, 'layer': 'text'})
        if not segs:
            txt = units.fmt_length(t1 - t0, ob(tf.get('m_oLinFormatOptions')) or {}, self.proj_len)
            pos = o + d * (t0 + t1) / 2
            out.append({'t': 'text', 'text': txt, 'origin': (pos + np.array([-d_txt[1], d_txt[0]]) * size * 0.3).tolist(), 'x': d_txt.tolist(), 'size': size,
                        'font': font.get('name') or 'Arial', 'halign': 1, 'valign': 2, 'anchor': True, 'elem': eid, 'layer': 'text'})
        return out
