"""c6x-rvtwrite item 19 PROBE (experimental, Autodesk sample / synthetic only): replay a Revit-made move onto the ORIGINAL file the way _move_roof builds it:
record body runs copied from Revit's moved file (same length required), record HEADER Outline.m_minmax and geometry-cache ZONE records (GRep bBox/tightbBox, Plane/GLine origins) shifted by d.
usage: rvt_move_set_probe.py BASE.rvt REVIT_MOVED.rvt OUT.rvt EID[,EID...] DX DY DZ"""
import sys, os, struct as _st, zlib as _zl
for lib in ('~/rvt-research', '~/rvt-research/write-lab', '~/rvt-research/edit-lab'): sys.path.insert(0, os.path.expanduser(lib))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import rvtedit
from rvtballet import edit as E
base, moved, out, ids = sys.argv[1], sys.argv[2], sys.argv[3], [int(x) for x in sys.argv[4].split(',')]
d = tuple(float(x) for x in sys.argv[5:8])
ea = rvtedit.Edit(base); eb = rvtedit.Edit(moved); g = ea.g; W = g.W; hs = 12 + W
for eid in ids:
    A = E._body(ea, eid); B = E._body(eb, eid); ta = g.e.trace(eid); tb = eb.g.e.trace(eid)
    sa, sb = ta[3][0][2], tb[3][0][2]; ra = bytes(A[sa:ta[3][-1][3]]); rb = bytes(B[sb:tb[3][-1][3]])
    if len(ra) != len(rb): sys.exit('REFUSED: record %d length differs' % eid)
    runs = []; i = 0
    while i < len(ra):
        if ra[i] != rb[i]:
            j = i
            while j + 1 < len(ra) and ra[j + 1] != rb[j + 1]: j += 1
            runs.append((sa + i, j - i + 1, rb[i:j + 1])); i = j + 1
        else: i += 1
    if runs: ea._rec_edit(eid, runs)
    T = g.template(eid); h = bytearray(T['hdr']); f = [(a, b) for n, a, b, v in T['hlog'] if n == 'Outline.m_minmax' and b - a == 48]
    if len(f) == 1:
        v = _st.unpack_from('<6d', h, f[0][0]); _st.pack_into('<6d', h, f[0][0], *[x + d[k % 3] for k, x in enumerate(v)]); g.replace_existing(eid, hdr=bytes(h))
    else: print('no single Outline in header of', eid, len(f))
pt = g.pt; nz = 0
for eid in ids:
    for st, ln in g.locate(eid)['zone']:
        z = bytearray(g.bj[st:st + ln]); dec = g.e.m.dec; dec.log = []; dec.trace = True
        dec.record(g.bj, st, False); n = 0
        for l in dec.log:
            o = l[2] - st
            if l[1] in ('GRep.m_bBox', 'GRep.m_tightbBox') and l[3] - l[2] == 48:
                v = _st.unpack_from('<6d', z, o); _st.pack_into('<6d', z, o, *[x + d[k % 3] for k, x in enumerate(v)]); n += 1
            elif l[1] in ('Plane.m_origin', 'GLine.m_origin') and l[3] - l[2] == 24:
                v = _st.unpack_from('<3d', z, o); _st.pack_into('<3d', z, o, *[x + d[k] for k, x in enumerate(v)]); n += 1
        if n:
            _st.pack_into('<I', z, 4 + W, _zl.adler32(bytes(z[4 + W + 8:])) & 0xffffffff)
            g.edits = getattr(g, 'edits', []) + [(st + ln + 0.25, lambda st=st, ln=ln, z=bytes(z): pt.replace(st, ln, z))]; nz += 1
print('zones shifted', nz)
ea.save(out); print('wrote', out)
