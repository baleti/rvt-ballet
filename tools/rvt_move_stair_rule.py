"""c6x-rvtwrite item 19 EXPERIMENT (not a product op, Autodesk/synthetic only): stair move by RULE, no Revit-made bytes used.
usage: rvt_move_stair_rule.py BASE.rvt OUT.rvt STAIR_EID DX DY 0 [REVIT_MOVED.rvt]   (the last arg only prints a field-by-field comparison)
Set = stair + closure over dependents and referenced ids restricted to the witnessed classes; per element: GLine.m_origin, Plane.m_origin, Trf.m_or,
ProfileRefPlane.m_attachmentPoint (+d), VarParam.m_val (+d[0] for odd index, +d[1] for even, witnessed x and y), header Outline.m_minmax and zone caches (+d)."""
import sys, os, re, struct as _st, zlib as _zl
for lib in ('~/rvt-research', '~/rvt-research/write-lab', '~/rvt-research/edit-lab'): sys.path.insert(0, os.path.expanduser(lib))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import rvtedit
from rvtballet import edit as E
base, out, stair = sys.argv[1], sys.argv[2], int(sys.argv[3]); d = tuple(float(x) for x in sys.argv[4:7])
ea = rvtedit.Edit(base); g = ea.g; W = g.W
WL = {'StairsElement', 'StairsRun', 'StairsTriserSymbol', 'StairsSupport', 'BaseRailing', 'BaseRailingSym', 'VarSketch', 'CurveElem', 'TopRail', 'ContinuousRailSymbol', 'Path3d', 'ProfileRefPlane'}
cls = lambda e: g.e.trace(e)[2].get('class')
ids = lambda e: {int(x) for l in g.e.trace(e)[3] if l[1] == 'ElementId.m_id' for x in re.findall(r'(\d+)', str(l[4]))[-1:] if int(x) < 2 ** 40}
S = {stair}; todo = [stair]
while todo:
    e = todo.pop()
    for n in set(ids(e)) | set(ea.dependents(e)):
        try: c = cls(n)
        except Exception: continue
        if c in WL and n not in S: S.add(n); todo.append(n)
print('set', len(S), sorted(S))
BAD = {'Group', 'GroupType', 'IndependentTag', 'Floor', 'Roof', 'Ceiling', 'DesignOption'}   # refuse: moving these needs more than the witnessed stair set
for e in sorted(S):
    for n in set(ea.dependents(e)) | ids(e):
        try: c = cls(n)
        except Exception: continue
        if n not in S and c in BAD: sys.exit('REFUSED: stair element %d is tied to a %s (%d); the stair rule only moves a free stair set (no group, no host floor/roof/ceiling), file untouched' % (e, c, n))
FIELDS = {'GLine.m_origin': 'v', 'Plane.m_origin': 'v', 'Trf.m_or': 'v', 'ProfileRefPlane.m_attachmentPoint': 'v'}
for e in sorted(S):
    B = E._body(ea, e); tr = g.e.trace(e)[3]; runs = []; vp = 0
    for l in tr:
        if l[1] in FIELDS and l[3] - l[2] == 24:
            v = _st.unpack_from('<3d', B, l[2]); runs.append((l[2], 24, _st.pack('<3d', *[a + b for a, b in zip(v, d)])))
        elif l[1] == 'VarParam.m_val' and l[3] - l[2] == 8:
            vp += 1; v = _st.unpack_from('<d', B, l[2])[0]; ax = 0 if vp % 2 == 1 else 1
            if d[ax]: runs.append((l[2], 8, _st.pack('<d', v + d[ax])))
    if runs: ea._rec_edit(e, runs)
    T = g.template(e); h = bytearray(T['hdr']); f = [(a, b) for n, a, b, v in T['hlog'] if n == 'Outline.m_minmax' and b - a == 48]
    if len(f) == 1:
        v = _st.unpack_from('<6d', h, f[0][0]); _st.pack_into('<6d', h, f[0][0], *[x + d[k % 3] for k, x in enumerate(v)]); g.replace_existing(e, hdr=bytes(h))
pt = g.pt; nz = 0
for e in sorted(S):
    for st, ln in g.locate(e)['zone']:
        z = bytearray(g.bj[st:st + ln]); dec = g.e.m.dec; dec.log = []; dec.trace = True; dec.record(g.bj, st, False); n = 0
        for l in dec.log:
            o = l[2] - st
            if l[1] in ('GRep.m_bBox', 'GRep.m_tightbBox') and l[3] - l[2] == 48:
                v = _st.unpack_from('<6d', z, o); _st.pack_into('<6d', z, o, *[x + d[k % 3] for k, x in enumerate(v)]); n += 1
            elif l[1] in ('Plane.m_origin', 'GLine.m_origin') and l[3] - l[2] == 24:
                v = _st.unpack_from('<3d', z, o); _st.pack_into('<3d', z, o, *[x + d[k] for k, x in enumerate(v)]); n += 1
        if n:
            _st.pack_into('<I', z, 4 + W, _zl.adler32(bytes(z[4 + W + 8:])) & 0xffffffff)
            g.edits = getattr(g, 'edits', []) + [(st + ln + 0.25, lambda st=st, ln=ln, z=bytes(z): pt.replace(st, ln, z))]; nz += 1
print('zones shifted', nz); ea.save(out); print('wrote', out)
