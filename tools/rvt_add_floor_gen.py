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
import math      # c4x-opusadds 2026-11-30: NaN/inf/zero/negative/far sizes went straight into the floor geometry; refuse before anything is read or written
if not all(math.isfinite(v) for v in (x0, y0, W, D)) or W < 0.1 or D < 0.1 or max(abs(x0), abs(y0), abs(x0 + W), abs(y0 + D)) > 105600:
    raise SystemExit('REFUSED: floor rectangle must be finite, at least 0.1 ft per side and inside 20 miles (105600 ft) of the origin (got %r); nothing written' % ((x0, y0, W, D),))
import rvt_layout_guard as _lg
_y = _lg.year_of(base)
if _y not in ('2024', '2025', '2026'):      # c4x-opusadds 2026-11-30 (queue 120): 2026 opened after VM PASS (c4x-st26j, Snowdon Structural 2026, 8/8 present, untouched 100%)
    raise AssertionError('floor ADD is only judge-verified for Revit 2024-2026 (this base is %s); nothing written' % _y)
genlib2.YEAR = int(_y)      # c4x-opusadds 2026-11-29: per-year fit (files/floorfit_2025.json from a Revit 2025 floors12 witness); the 2024 offsets wrote the bbox over Revit 2025's id slots (VM flp: 5 of 8 dropped)
g = rvtgen.Gen(base); G2 = rvtgen.Gen(tf)
new = sorted(set(G2.e.m.ids) - set(g.e.m.ids))
_gone = set(g.e.m.ids) - set(G2.e.m.ids)
# c4x-opusadds 2026-11-29 (queue 53/55): a Revit witness save regenerates its warning bookkeeping (PostedWarningElem added/removed: HVAC 2025 -1/+67,
# chained floor +1), which is not part of the floor; ignore that churn only (any other class still refuses), and refuse below if a floor record names one of those ids
_warn = {i for i in new if G2.template(i)['cls'] == 'PostedWarningElem'} | {i for i in _gone if g.template(i)['cls'] == 'PostedWarningElem'}
new = [i for i in new if i not in _warn]; _gone -= _warn
if _gone: raise AssertionError('BASE is not the template project: %d base ids missing from template (e.g. %s)' % (len(_gone), sorted(_gone)[:3]))
if len(new) != 8: raise AssertionError('template has %d extra elements, expected 8%s' % (len(new), ' (TEMPLATE must be a Revit-saved copy of BASE with exactly one floor added; a chained add, or BASE passed as TEMPLATE, is not supported)' if not new else ''))
FT = genlib2.FloorTpl(G2, new)
# c1x-rvtadd item 251: orientation guard. The Floor item layout (1 byte shift landscape, 2/4 bytes portrait) and the span-arrow size (shorter side) depend on whether W<D, and the fit is anchored
# to ONE template. A requested rect of the other orientation than the template floor (landscape template + portrait rect, or the reverse) was built and would read a wrong floor in Revit
# (the Area 0 class of item 224): refuse it, nothing written.
_thl = {x[0]: x for x in FT.T['fl']['hlog']}
_tmm = struct.unpack_from('<6d', FT.T['fl']['hdr'], _thl['Outline.m_minmax'][1])
if ((_tmm[3] - _tmm[0]) < (_tmm[4] - _tmm[1])) != (W < D):
    raise SystemExit('REFUSED: the template floor is %s but the requested floor is %s; the floor layout and span arrow depend on the orientation, so use a Revit-made template of the same orientation (W>=D landscape, W<D portrait); nothing written' % ('portrait' if (_tmm[3] - _tmm[0]) < (_tmm[4] - _tmm[1]) else 'landscape', 'portrait' if W < D else 'landscape'))
if _y != '2024':      # fitted offsets are only valid on blobs of the length they were fitted on
    _fit = genlib2._floorfit()
    _bad = [(r + '.' + k, len(FT.T[r][k]), _fit[r + '.' + k].get('len')) for r in genlib2.FLOOR_ROLES for k in ('hdr', 'rec', 'item') if _fit.get(r + '.' + k, {}).get('len') not in (None, len(FT.T[r][k]))]
    if _bad or any('len' not in v for v in _fit.values()): raise SystemExit('REFUSED: template floor records differ in length from the ones the %s fit was made on (%s); nothing written' % (_y, _bad[:3] or 'fit without lengths'))
# c1x-rvtadd 2026-11-30 (item 224): identity self-check. Rebuilding the TEMPLATE's own rectangle from the fit must reproduce the template records (VM pair nf224b: a
# portrait 5x20 Revit floor on Snowdon Electrical 2024 differs from the landscape floors12 fit in the span-arrow values (W-based, not D-based) and in the Floor item layout; the
# fit then wrote wrong values at fixed offsets and the floor read Area 0 in Revit). If the fit cannot reproduce its own template, refuse instead of writing a wrong floor.
def _identity_check():
    import json as _j
    _hl = {x[0]: x for x in FT.T['fl']['hlog']}
    _mm = struct.unpack_from('<6d', FT.T['fl']['hdr'], _hl['Outline.m_minmax'][1])
    _r = genlib2.make_floor(g, FT, list(FT.ids), _mm[0], _mm[1], _mm[3] - _mm[0], _mm[4] - _mm[1])
    _fit = genlib2._floorfit(); _bad = []
    for _role, (_hd, _rc, _it, _n, _row) in zip(genlib2.FLOOR_ROLES, _r):
        for _k, _out in (('hdr', _hd), ('rec', _rc), ('item', _it)):
            _t = FT.T[_role][_k]
            if len(_t) != len(_out): _bad.append(_role + '.' + _k + ' len'); continue
            _ok = {o for off in _fit.get(_role + '.' + _k, {}).get('found', {}) for o in range(int(off), int(off) + 8)}
            _stamp = set(range(8, 12)) if _k == 'item' else set(range(12, 16)) if _k == 'rec' else set()
            for _p in range(len(_t)):
                if _t[_p] == _out[_p] or _p in _stamp: continue
                if _p in _ok:
                    _o = max(o for o in range(int(_p) - 7, int(_p) + 1) if str(o) in _fit[_role + '.' + _k]['found'])
                    _a, _b = struct.unpack_from('<d', _t, _o)[0], struct.unpack_from('<d', _out, _o)[0]
                    if abs(_a - _b) <= 1e-6 * max(1.0, abs(_a)): continue
                _bad.append(_role + '.' + _k + '@' + str(_p)); break
    return _bad
_idc = _identity_check()
def _reanchor():
    """c1x-rvtadd item 236: the fit's offsets are exact for the file it was made on; another file can hold the same doubles a few bytes later (nf235: a 1-byte shift in the Floor item).
    For each fitted double whose template value differs from the fit's prediction at the template rectangle, move the offset to the single position within +-8 bytes where the template does hold that value.
    Ambiguous or missing: leave it (the identity check below then refuses). Modifies only the in-memory fit."""
    _hl = {x[0]: x for x in FT.T['fl']['hlog']}; _mm = struct.unpack_from('<6d', FT.T['fl']['hdr'], _hl['Outline.m_minmax'][1])
    _ft = genlib2._ffeats(_mm[0], _mm[1], _mm[3] - _mm[0], _mm[4] - _mm[1]); _fit = genlib2._floorfit(); _n = 0
    for _rk, _v in _fit.items():
        _role, _k = _rk.split('.'); _t = FT.T[_role][_k]; _nf = {}
        for _off, (_fn, _co) in _v.get('found', {}).items():
            _off = int(_off); _pr = sum(c * _ft[f] for f, c in zip(_fn, _co)); _tol = 1e-6 * max(1.0, abs(_pr))
            _ok = _off + 8 <= len(_t) and abs(struct.unpack_from('<d', _t, _off)[0] - _pr) <= _tol
            if not _ok and _pr != 0:
                _c = [_off + d for d in range(-8, 9) if d and 0 <= _off + d <= len(_t) - 8 and abs(struct.unpack_from('<d', _t, _off + d)[0] - _pr) <= _tol and str(_off + d) not in _v['found']]
                if len(_c) == 1: _off = _c[0]; _n += 1
            _nf[str(_off)] = [_fn, _co]
        _v['found'] = _nf
    return _n
if _idc and 'REANCHOR_OFF' not in os.environ:
    _moved = _reanchor(); _idc = _identity_check()
    if not _idc: print('fit re-anchored: %d offsets moved to match the template layout; identity check passes' % _moved)
if _idc: raise SystemExit('REFUSED: the floor fit does not reproduce the template floor from its own rectangle (%d record parts differ, e.g. %s); the template floor has a different shape or layout than the fit (portrait vs landscape?). Nothing written' % (len(_idc), _idc[:4]))
_pr = _lg.phase_swap_refusal([FT.T[r][k] for r in FT.T for k in ('hdr', 'rec', 'item')], lambda i: G2.template(i)['cls'] if i in G2.e.m.ids else None, W=g.W)
if _pr: raise SystemExit(_pr)      # c4x-opusadds 2026-11-29 (queue 58): make_floor's setphase would rewrite a foreign id 7019
cls = [G2.template(i)['cls'] for i in new]
if _warn and any(struct.pack('<Q', w) in FT.T[r][k] for w in _warn for r in FT.T for k in ('hdr', 'rec', 'item')):
    raise SystemExit('REFUSED: the template floor records reference a regenerated warning element; nothing written')
if cls != ['SketchPlane', 'VarSketch', 'Floor'] + ['CurveElem'] * 5: raise AssertionError('template classes %s' % cls)
et = g._et(); n = struct.unpack_from('<I', et, 2)[0]
best = max(range(n), key=lambda k: (struct.unpack_from('<I', et, 6 + 40 * k + 12)[0], struct.unpack_from('<I', et, 6 + 40 * k + 8)[0]))
ea, eb, _ = struct.unpack_from('<3I', et, 6 + 40 * best + 8); tr = (ea, eb, eb)
if _y in ('2025', '2026'):      # the target partition's newest CREATION episode (lab replay of Revit's Floor.Create, rows 1056x3, VM fl25 PASS); the global pick is the row pattern Revit 2025 drops elsewhere (text b72, grid b76, sheet b77)
    _cf, _c1, _ = g.best_triple(own_partition=True, by_created=True)
    if _y == '2026' and _cf != _c1: raise SystemExit('REFUSED: newest creation row of %s has f0 %d != f1 %d (Revit 2026 drops that pattern, level b35/b45); nothing written' % (g.pn, _cf, _c1))
    tr = (_cf, _cf, _cf); print('%s: partition' % _y, g.pn, 'creation-episode triple', tr)
nids = []
for _ in range(8): nids.append(g.nextid); g.nextid += 1
_f2ff = set()
if _y in ('2025', '2026'):      # Revit's own rows keep f2 = 0xffffffff on the span-arrow CurveElem (fl25 witness (1060,1060,ffffffff)): copy that marker from the template rows
    _te = G2._et(); _tn = struct.unpack_from('<I', _te, 2)[0]
    _trw = {struct.unpack_from('<Q', _te, 6 + 40 * k)[0]: struct.unpack_from('<3I', _te, 6 + 40 * k + 8) for k in range(_tn)}
    _f2ff = {k for k, t_ in enumerate(new) if _trw.get(t_, (0, 0, 0))[2] == 0xffffffff}
for _k, (hd, rec, it, nid, row) in enumerate(genlib2.make_floor(g, FT, nids, x0, y0, W, D)):
    r = bytearray(row); struct.pack_into('<3I', r, 8, *((tr[0], tr[1], 0xffffffff) if _k in _f2ff else tr)); g.new.append((hd, rec, it, nid)); g.rows.append(bytes(r))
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
if os.environ.get('RVT_FLOOR_CHAIN') == '1' and not os.environ.get('HDR_SKIP'):      # c4x-opusadds 2026-11-30 q132 (lab, default off until VM): a base that already
    import frontnew; _fk = frontnew.front_new_count(g.bj, g.W)                         # carries writer/Revit-new elements at the front of its header chain: place the
    if _fk: os.environ['HDR_SKIP'] = str(_fk); print('chained add: new headers and records placed after the base\'s %d front-new elements' % _fk)      # new block after them, records following (rvtgen q129)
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
