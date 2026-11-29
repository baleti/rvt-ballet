"""c3x-rvtadd item 165: EXPERIMENTAL Floor ADD (8 records: SketchPlane, VarSketch, Floor, 4 boundary CurveElem, span-arrow CurveElem) on a Revit-saved 2024 project,
cloned from a Revit-made floor in TEMPLATE (same project family: level and floor type ids are taken from the template, so BASE and TEMPLATE must be the same project).
usage: rvt_add_floor_gen.py BASE TEMPLATE OUT X0 Y0 W D   (feet). Latest edit: lists holding an existing floor id get the new id; else the unique empty-list context seen in Revit's HVAC 2024 pair, else REFUSED."""
import sys, os, struct
def _refuse_hook(t, v, tb):
    if issubclass(t, (KeyboardInterrupt, SystemExit)): return sys.__excepthook__(t, v, tb)
    hint = ' (the file looks truncated or damaged)' if t.__name__ == 'error' and 'unpack' in str(v) else ''
    sys.stderr.write('REFUSED: input could not be read or edited safely (%s: %s)%s; nothing written\n' % (t.__name__, str(v)[:160], hint)); sys.exit(2)
sys.excepthook = _refuse_hook
WL = os.path.expanduser('~/rvt-research/write-lab'); sys.path[:0] = [WL, os.path.expanduser('~/rvt-research'), os.path.dirname(os.path.abspath(__file__))]; os.environ['RVT_GEOM'] = '1'
import rvtgen, genlib, genlib2, adiff, rvt_geometry as G
base, tf, out = sys.argv[1:4]; x0, y0, W, D = map(float, sys.argv[4:8])
import rvt_layout_guard as _lg
_y = _lg.year_of(base)
if _y != '2024': raise AssertionError('floor ADD is only judge-verified for Revit 2024 (this base is %s): Revit 2025 silently drops the add (c6x item 81)' % _y)
g = rvtgen.Gen(base); G2 = rvtgen.Gen(tf)
new = sorted(set(G2.e.m.ids) - set(g.e.m.ids))
_gone = set(g.e.m.ids) - set(G2.e.m.ids)
if _gone: raise AssertionError('BASE is not the template project: %d base ids missing from template (e.g. %s)' % (len(_gone), sorted(_gone)[:3]))
if len(new) != 8: raise AssertionError('template has %d extra elements, expected 8' % len(new))
FT = genlib2.FloorTpl(G2, new)
_pr = _lg.phase_swap_refusal([FT.T[r][k] for r in FT.T for k in ('hdr', 'rec', 'item')], lambda i: G2.template(i)['cls'] if i in G2.e.m.ids else None, W=g.W)
if _pr: raise SystemExit(_pr)      # c4x-opusadds 2026-11-29 (queue 58): make_floor's setphase would rewrite a foreign id 7019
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
# Revit also registers the new floor in the id lists of overlapping RoomElem headers (item 169): carry over those header changes from the template.
# Only the exact pattern seen (same length+8, one inserted id == template floor id, one count +1) is accepted; anything else is REFUSED.
import hdrdiff_helper as _H
_HC = _H.changed_headers(base, tf, new[2], fid)
EXF = sorted(e for e, v in G.file_geometry_index(base).items() if str(v) == 'Floor')
EMPTY = bytes.fromhex('00000000008228010000000000928a0100000000000100000000000000ffffffffffffffff0100000000000000ffffffffffffffff')
import bisect, array
def _lists_with_all(raw, floors):
    """maximal [count u32][ids u64 ascending][...] runs that contain EVERY existing floor id: returns (count_pos, n, first_pos)"""
    f0 = struct.pack('<Q', min(floors)); res = []; k = -1
    while True:
        k = raw.find(f0, k + 1)
        if k < 0: break
        # walk back over ascending u64 ids (< 2^40) to the run start, then require the count word to equal the run length found going forward from the start
        s0 = k
        while s0 - 8 >= 4:
            v = struct.unpack_from('<Q', raw, s0 - 8)[0]
            if v >= 1 << 40 or v >= struct.unpack_from('<Q', raw, s0)[0]: break
            s0 -= 8
        for st in range(s0, k + 1, 8):
            n = struct.unpack_from('<I', raw, st - 4)[0]
            if not 1 <= n < 200000 or st + 8 * n > len(raw): continue
            ids = struct.unpack_from('<%dQ' % n, raw, st)
            if any(i >= 1 << 40 for i in ids) or list(ids) != sorted(ids): continue
            if set(floors) <= set(ids) and (st - 4, n, st) not in res: res.append((st - 4, n, st))
    return res
_exfloors = sorted(i for i in g.e.m.ids if G2.template(i)['cls'] == 'Floor' and i not in new) if False else []
def _latest(raw):
    floors = [i for i in g.e.m.ids if i not in set(new) and str(G.file_geometry_index(base).get(i)) == 'Floor'] if False else EXF
    if not floors:
        if raw.count(EMPTY) != 1: raise AssertionError('Latest floor registry grammar not recognised (%d empty-list candidates)' % raw.count(EMPTY))
        p = len(EMPTY) + raw.find(EMPTY) - 8
        o = bytearray(raw); assert o[p-4:p] == b'\0\0\0\0' and o[p-8:p-4] == b'\1\0\0\0'
        o[p-4:p] = struct.pack('<I', 1); o[p:p] = struct.pack('<Q', fid); return bytes(o)
    c = _lists_with_all(raw, floors)
    if len(c) != 1: raise AssertionError('Latest floor registry grammar not recognised (%d lists hold every existing floor)' % len(c))
    cp, n, st = c[0]; ids = list(struct.unpack_from('<%dQ' % n, raw, st)); at = bisect.bisect(ids, fid)
    o = bytearray(raw); o[st + 8 * at:st + 8 * at] = struct.pack('<Q', fid); o[cp:cp + 4] = struct.pack('<I', n + 1); return bytes(o)
g.latest_edits = [('Latest', _latest)]; g.edits = []
for _i, _hd in _HC.items(): g.replace_existing(_i, hdr=_hd); print('room header updated', _i)
g.itag = FT.T['sp']['item'][16:18]
import rvt_layout_guard; rvt_layout_guard.atomic_commit(g, out, base); print('wrote', out, 'floor id', fid, 'ids', nids)
if os.environ.get('RVT_FLOOR_VERIFY') == '1':    # ~4 min: reader diff BASE vs OUT must show exactly the 8 declared ids added, none removed, only helper-patched headers changed
    import subprocess, json, tempfile
    _j = tempfile.mktemp(suffix='.json')
    try:
        subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'rvt_diff.py'), '--max', '1000', '--json', _j, base, out], check=True, capture_output=True)
        _r = json.load(open(_j)); _ch = {c['id'] for c in _r['changed']}
        if _r['added'] != nids or _r['n_removed'] or not _ch <= set(_HC) or any(c['rec_len'][0] != c['rec_len'][1] for c in _r['changed']):
            os.remove(out); raise AssertionError('post-build verify failed (added %s removed %d changed %s); output deleted' % (_r['added'][:10], _r['n_removed'], sorted(_ch)[:10]))
        print('verify ok: added 8, removed 0, changed headers', sorted(_ch))
    finally:
        if os.path.exists(_j): os.remove(_j)
