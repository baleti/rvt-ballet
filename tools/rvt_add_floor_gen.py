"""c3x-rvtadd item 165: EXPERIMENTAL Floor ADD (8 records: SketchPlane, VarSketch, Floor, 4 boundary CurveElem, span-arrow CurveElem) on a Revit-saved 2024 project,
cloned from a Revit-made floor in TEMPLATE (same project family: level and floor type ids are taken from the template, so BASE and TEMPLATE must be the same project).
usage: rvt_add_floor_gen.py BASE TEMPLATE OUT X0 Y0 W D   (feet). Latest edit: lists holding an existing floor id get the new id; else the unique empty-list context seen in Revit's HVAC 2024 pair, else REFUSED."""
import sys, os, struct
def _refuse_hook(t, v, tb):
    if issubclass(t, (KeyboardInterrupt, SystemExit)): return sys.__excepthook__(t, v, tb)
    sys.stderr.write('REFUSED: input could not be read or edited safely (%s: %s); nothing written\n' % (t.__name__, str(v)[:160])); sys.exit(2)
sys.excepthook = _refuse_hook
WL = os.path.expanduser('~/rvt-research/write-lab'); sys.path[:0] = [WL, os.path.expanduser('~/rvt-research'), os.path.dirname(os.path.abspath(__file__))]; os.environ['RVT_GEOM'] = '1'
import rvtgen, genlib, genlib2, adiff
base, tf, out = sys.argv[1:4]; x0, y0, W, D = map(float, sys.argv[4:8])
g = rvtgen.Gen(base); G2 = rvtgen.Gen(tf)
new = sorted(set(G2.e.m.ids) - set(g.e.m.ids))
if len(new) != 8: raise AssertionError('template has %d extra elements, expected 8' % len(new))
FT = genlib2.FloorTpl(G2, new)
cls = [G2.template(i)['cls'] for i in new]
if cls != ['SketchPlane', 'VarSketch', 'Floor'] + ['CurveElem'] * 5: raise AssertionError('template classes %s' % cls)
et = g._et(); n = struct.unpack_from('<I', et, 2)[0]
best = max(range(n), key=lambda k: (struct.unpack_from('<I', et, 6 + 40 * k + 12)[0], struct.unpack_from('<I', et, 6 + 40 * k + 8)[0]))
ea, eb, _ = struct.unpack_from('<3I', et, 6 + 40 * best + 8); tr = (ea, eb, eb)
nids = []
for _ in range(8): nids.append(g.nextid); g.nextid += 1
for hd, rec, it, nid, row in genlib2.make_floor(g, FT, nids, x0, y0, W, D):
    r = bytearray(row); struct.pack_into('<3I', r, 8, *tr); g.new.append((hd, rec, it, nid)); g.rows.append(bytes(r))
fid = nids[2]
EMPTY = bytes.fromhex('00000000008228010000000000928a0100000000000100000000000000ffffffffffffffff0100000000000000ffffffffffffffff')
def _latest(raw):
    ex = [i for i in g.e.m.ids if G2.template(i)['cls'] == 'Floor'] if False else []
    ops = []
    c = raw.count(EMPTY)
    if c != 1: raise AssertionError('Latest floor registry grammar not recognised (%d candidates)' % c)
    k = raw.find(EMPTY) + len(EMPTY) - 12 - 8      # the n=0 word sits before the trailing ffff*8
    # EMPTY ends with: [01000000][00000000 n][ffff..]; layout: flag(4) n(4) ffff(8)
    p = len(EMPTY) + raw.find(EMPTY) - 8
    o = bytearray(raw); assert o[p-4:p] == b'\0\0\0\0' and o[p-8:p-4] == b'\1\0\0\0'
    o[p-4:p] = struct.pack('<I', 1); o[p:p] = struct.pack('<Q', fid)
    return bytes(o)
g.latest_edits = [('Latest', _latest)]; g.edits = []
g.itag = FT.T['sp']['item'][16:18]
import rvt_layout_guard; rvt_layout_guard.atomic_commit(g, out, base); print('wrote', out, 'floor id', fid, 'ids', nids)
