#!/usr/bin/env python3
"""solver.spatial_learn (lane geometry, c5x-opussolvergeom): learn the MOVE field rule table from Revit-made witnesses.

usage: spatial_learn.py TWINS.json OUT.jsonl
TWINS.json: [[twin_dir, n_changed, [ids...]], ...] (dirs under ~/c2x-diff holding base.rvt / after.rvt made by Revit in the offline VM).
For every changed element whose instance transform (Trf.m_or) moved by a pure translation d (rotation part unchanged), every decoded
field of its record ('log'), header ('hlog') and zone cache items ('zone') is classified base -> after:
  same | translate (every xyz triple of the field moved by exactly d; boxes: both corners) | translate_xy (2D points by d.xy) | other.
Other changed elements of the same twin are classified the same way with the twin's d (co-moved / dependent records).
One JSON line per (twin, element): {twin, eid, cls, d, fields: [[part, name, idx, kind, len]]}. Read-only; Autodesk samples / synthetic only.
"""
import os, sys, json, struct, math
for _lib in ('~/rvt-research', '~/rvt-research/write-lab', '~/rvt-research/edit-lab'):
    _p = os.path.expanduser(_lib)
    if _p not in sys.path: sys.path.insert(0, _p)

TOL = 1e-9


def fields(g, e):
    """[(part, name, raw bytes)] of element e: record log, header log, zone items (decoded by the reader's own trace)"""
    T = g.template(e); out = []
    for part, buf in (('log', bytes(T['rec'])), ('hlog', bytes(T['hdr']))):
        out += [(part, n, buf[a:b]) for n, a, b, v in T[part]]
    for st, ln in g.locate(e)['zone']:
        dd = g.e.m.dec; dd.log = []; dd.trace = True; dd.record(g.bj, st, False)
        out += [('zone', l[1], bytes(g.bj[l[2]:l[3]])) for l in dd.log]
    return T['cls'], out


def classify(b0, b1, d):
    if b0 == b1: return 'same'
    if len(b0) != len(b1): return 'other_len'
    if len(b0) % 8 or not b0: return 'other'
    n = len(b0) // 8; v0 = struct.unpack('<%dd' % n, b0); v1 = struct.unpack('<%dd' % n, b1)
    if any(x != x for x in v0 + v1): return 'other'
    if n % 3 == 0 and all(math.isclose(v1[i], v0[i] + d[i % 3], rel_tol=0, abs_tol=TOL) for i in range(n)): return 'translate'
    if n % 2 == 0 and all(math.isclose(v1[i], v0[i] + d[i % 2], rel_tol=0, abs_tol=TOL) for i in range(n)): return 'translate_xy'
    return 'other'


def trf(fl):
    for p, n, b in fl:
        if p == 'log' and n == 'Trf.m_or' and len(b) == 24: return struct.unpack('<3d', b)
    return None


def rot(fl):
    for p, n, b in fl:
        if p == 'log' and n == 'Trf.m_3x3' and len(b) == 72: return b
    return None


def main(twins, out):
    import rvtgen
    done = set()
    if os.path.exists(out):
        for l in open(out):
            try: done.add(json.loads(l)['twin'])
            except Exception: pass
    for D, n, ids in twins:
        if D in done: continue
        base = os.path.expanduser('~/c2x-diff/%s/base.rvt' % D); after = os.path.expanduser('~/c2x-diff/%s/after.rvt' % D)
        rows = []
        try:
            gB, gA = rvtgen.Gen(base), rvtgen.Gen(after)
            F = {}
            for e in ids:
                try: F[e] = (fields(gB, e), fields(gA, e))
                except Exception as x: rows.append({'twin': D, 'eid': e, 'err': str(x)[:120]})
            d = None; d_src = None
            for e, ((cB, fB), (cA, fA)) in F.items():
                a, b = trf(fB), trf(fA)
                if a and b and a != b and rot(fB) == rot(fA): d = tuple(y - x for x, y in zip(a, b)); d_src = 'Trf'; break
            if d is None:      # walls / floors / curves have no Trf: a header outline whose two corners moved by the same vector gives d
                for e, ((cB, fB), (cA, fA)) in F.items():
                    oB = [b for p, n, b in fB if p == 'hlog' and n == 'Outline.m_minmax' and len(b) == 48]
                    oA = [b for p, n, b in fA if p == 'hlog' and n == 'Outline.m_minmax' and len(b) == 48]
                    if len(oB) == 1 and len(oA) == 1 and oB != oA:
                        u, v = struct.unpack('<6d', oB[0]), struct.unpack('<6d', oA[0])
                        dd = [v[i] - u[i] for i in range(6)]
                        if all(abs(dd[i] - dd[i + 3]) < 1e-9 for i in range(3)): d = tuple(dd[:3]); d_src = 'outline'; break
            for e, ((cB, fB), (cA, fA)) in F.items():
                if d is None: rows.append({'twin': D, 'eid': e, 'cls': cB, 'skip': 'no pure translation in twin'}); continue
                if [x[:2] for x in fB] != [x[:2] for x in fA]: rows.append({'twin': D, 'eid': e, 'cls': cB, 'd': d, 'skip': 'layout differs'}); continue
                rows.append({'twin': D, 'eid': e, 'cls': cB, 'd': d, 'd_src': d_src, 'fields': [[p, nm, i, classify(b0, b1, d), len(b0)] for i, ((p, nm, b0), (_, _, b1)) in enumerate(zip(fB, fA))]})
        except Exception as x:
            rows.append({'twin': D, 'err': str(x)[:200]})
        with open(out, 'a') as fh:
            for r in rows: fh.write(json.dumps(r) + '\n')
        print(D, [(r.get('eid'), r.get('cls'), r.get('skip') or r.get('err') or 'ok') for r in rows], flush=True)


if __name__ == '__main__':
    main(json.load(open(sys.argv[1])), sys.argv[2])
