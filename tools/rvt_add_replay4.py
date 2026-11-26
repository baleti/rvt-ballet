"""c2x-opusadds 2026-11-26: EXPERIMENTAL element ADD for Revit 2020-2023 files (4-byte ids) by REPLAY of a Revit witness pair made from the
same vendor file: A = Revit's SaveAs of the base with no change, X = Revit's SaveAs after one API add (tools/rvt_add_witness_vm_y.py).
Records: the COUNT new elements of X (ids FIRST..FIRST+COUNT-1) are copied with ids remapped to the base's next ids; their ElemTable rows get
(f1,f1,f1) of the base's newest row (f2 kept at 0xffffffff where Revit wrote it), as Revit 2020-2023 wrote for sheet/view/floor witnesses.
Global/Latest: every edit of the A->X diff is replayed with ANCHORS: old bytes plus surrounding context, grown until unique in A, must be found
exactly once in the base; the replay onto A itself must give X byte for byte. Any miss refuses with nothing written. Ids inside inserted
bytes are remapped. Not a general rule: judge every output in the Revit VM.
usage: rvt_add_replay4.py BASE A X FIRST COUNT OUT"""
import sys, os, struct, re
def _refuse_hook(t, v, tb):
    if issubclass(t, (KeyboardInterrupt, SystemExit)): return sys.__excepthook__(t, v, tb)
    sys.stderr.write('REFUSED: input could not be read or edited safely (%s: %s); nothing written\n' % (t.__name__, str(v)[:160])); sys.exit(2)
sys.excepthook = _refuse_hook
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research'), HERE, os.path.join(HERE, '..')]; os.environ['RVT_GEOM'] = '1'
import rvtgen, adiff
from genlib2 import restamp
import rvt_layout_guard as LG, rvt_geometry as GEO

def diff_events(x, y, K=24, WIN=1500):
    """edit list (x_off, x_old, y_new) turning x into y: greedy resync on the nearest K-byte match within WIN skipped bytes"""
    i = j = 0; ev = []
    while i < len(x) and j < len(y):
        if x[i] == y[j]: i += 1; j += 1; continue
        best = None
        for s in range(WIN):
            for a in range(s + 1):
                b = s - a
                if i + a + K <= len(x) and x[i + a:i + a + K] == y[j + b:j + b + K]: best = (a, b); break
            if best: break
        if not best: raise AssertionError('witness Latest diff did not resync at %d/%d' % (i, j))
        a, b = best; ev.append((i, x[i:i + a], y[j:j + b])); i += a; j += b
    if i < len(x) or j < len(y): ev.append((i, x[i:], y[j:]))
    return ev

def anchors(x, ev):
    """per edit: (x offset, old, new); anchoring happens against each target in apply()"""
    return [(off, old, new, x) for off, old, new in ev]

def _locate(x, off, old, raw, LMAX=512):
    """position in raw of the edit at x[off:off+len(old)]: context both sides, else left only, else right only; each pattern must be
    unique in x (the witness base) AND in raw, with the smallest such context (16..LMAX bytes)"""
    for mode in ('both', 'left', 'right'):
        L = 16
        while L <= LMAX:
            l = x[max(0, off - L):off] if mode != 'right' else b''
            r = x[off + len(old):off + len(old) + L] if mode != 'left' else b''
            pat = l + old + r; k = x.find(pat)
            if x.find(pat, k + 1) < 0:      # unique in the witness base
                q = raw.find(pat)
                if q >= 0 and raw.find(pat, q + 1) < 0: return q + len(l)
                if q < 0: break      # longer context of this mode cannot be found either
            L *= 2
    raise AssertionError('edit at %d (old %s) has no anchor unique in both the witness base and this base' % (off, old.hex()[:24]))

def apply(raw, anc, remap):
    hits = sorted(((_locate(x, off, old, raw), len(old), remap(new)) for off, old, new, x in anc), reverse=True)
    for (k1, n1, _), (k2, n2, _) in zip(hits[1:], hits[:-1]):
        if k1 + n1 > k2: raise AssertionError('overlapping edits')
    b = bytearray(raw)
    for k, n, new in hits: b[k:k + n] = new
    return bytes(b)

if __name__ == '__main__':
    base, A, X, first, cnt, out = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), int(sys.argv[5]), sys.argv[6]
    LG.require_year(base, ('2020', '2021', '2022', '2023') + (('2024', '2025', '2026') if os.environ.get('RVT_REPLAY_W8') else ()), 'replay ADD (2024+ only with lab RVT_REPLAY_W8)'); LG.same_year(base, X); LG.same_year(base, A)
    from rvtballet.save import worksharing_state
    _ws = worksharing_state(open(base, 'rb').read())
    if not (_ws or '').startswith('Not enabled'): raise SystemExit('REFUSED: workshared model (%r): ADD would lack worksets/central bookkeeping; nothing written' % (_ws,))
    g = rvtgen.Gen(base); W = g.W; GX = rvtgen.Gen(X); GA = rvtgen.Gen(A)
    if GX.W != W or GA.W != W: raise SystemExit('REFUSED: base and witness id widths differ (%d/%d/%d); nothing written' % (W, GA.W, GX.W))
    if W != 4 and not os.environ.get('RVT_REPLAY_W8'): raise SystemExit('REFUSED: element ids are %d bytes, this tool is for 4-byte (2020-2023) files (lab: RVT_REPLAY_W8=1 for 2024+); nothing written' % W)
    IDF = g.IDF; tids = list(range(first, first + cnt))
    gap = first - GA.nextid if os.environ.get('RVT_REPLAY4_GAP') else 0      # lab: Revit allocated and discarded ids before the add (2023 railing: 7)
    if gap < 0 or GA.nextid + gap != first or GX.nextid != first + cnt: raise SystemExit('REFUSED: witness pair ids do not line up (A next %d, X next %d, expected %d/%d); nothing written' % (GA.nextid, GX.nextid, first, first + cnt))
    cls = [str(GX.template(t)['cls']) for t in tids]
    try: LG.check(GEO.file_geometry_index(base), GEO.file_geometry_index(X), first, [GX.template(t)[k] for t in tids for k in ('rec', 'hdr')])
    except AssertionError as e: raise SystemExit('REFUSED: %s; use a witness made by Revit from this same base; nothing written' % (e.args[0][0] if e.args and isinstance(e.args[0], tuple) else e,))
    g.itag = GX.template(first)['item'][W + 8:W + 10]
    et = g._et(); RW = g.RW; n = struct.unpack_from('<I', et, 2)[0]
    best = max(range(n), key=lambda k: (struct.unpack_from('<I', et, 6 + RW * k + 12)[0], struct.unpack_from('<I', et, 6 + RW * k + 8)[0]))
    eb = struct.unpack_from('<3I', et, 6 + RW * best + 8)[1]
    if len(g.e.m.parts) > 1:
        _cf = g.best_triple(own_partition=True, by_created=True)[0]
        if eb != _cf and not os.environ.get('RVT_REPLAY4_CF'): raise SystemExit('REFUSED: newest episode %d is not the newest creation episode %d of %s (pattern Revit drops); nothing written' % (eb, _cf, g.pn))
    if os.environ.get('RVT_REPLAY4_CF'): eb = g.best_triple(own_partition=True, by_created=True)[0]; print('lab: creation-episode triple', eb)
    nids = [g.nextid + gap + k for k in range(cnt)]; gids = [g.nextid + k for k in range(gap)]; g.nextid += gap + cnt
    if nids[0] <= g.maxid: raise SystemExit('REFUSED: ElemTable counter would collide with an existing id; nothing written')
    m = dict(zip(list(range(GA.nextid, first)) + tids, gids + nids))      # gap ids keep their offset (unused, as in Revit's file)
    def remap(b):
        if all(k == v for k, v in m.items()): return bytes(b)
        pat = re.compile(b'|'.join(re.escape(struct.pack(IDF, k)) for k in m), re.S)
        return pat.sub(lambda q: struct.pack(IDF, m[struct.unpack(IDF, q.group(0))[0]]), bytes(b))
    xa, xx = adiff.graw(A, 'Global/Latest'), adiff.graw(X, 'Global/Latest')
    try:
        anc = anchors(xa, diff_events(xa, xx))
        if apply(xa, anc, lambda b: b) != xx: raise AssertionError('replay onto the witness base does not reproduce the witness')
    except AssertionError as e: raise SystemExit('REFUSED: witness Latest diff cannot be replayed safely (%s); nothing written' % (e,))
    print('Latest edits', len(anc), 'self-check byte-equal')
    for t, nn in zip(tids, nids):
        T = GX.template(t)
        rec = g.stamp(remap(T['rec'])); item = restamp(remap(T['item']), W); hdr = remap(T['hdr'])
        row = bytearray(remap(T['row'])); f2 = struct.unpack_from('<I', row, 16)[0]
        struct.pack_into('<3I', row, 8, eb, eb, 0xffffffff if f2 == 0xffffffff else eb)
        g.new.append((hdr, rec, item, nn)); g.rows.append(bytes(row))
    def _lp(raw):
        try: return apply(raw, anc, remap)
        except AssertionError as e: raise SystemExit('REFUSED: %s; nothing written' % (e,))
    g.latest_edits = [('Latest', _lp)]; g.edits = []
    if os.environ.get('RVT_REPLAY4_EXIST'):
        # lab option: Revit's add also rewrites EXISTING elements (floor: the column it joins gets the floor in ElementParents.m_deletion;
        # view: DBViewGraphSchedColumn header). Candidates = rows whose ElemTable triple Revit bumped; carry Revit's new header/record when the
        # base still holds exactly A's bytes, else refuse
        ra, rx = GA._etrows(), GX._etrows(); carried = []
        for i in sorted(ra):
            if i not in rx or ra[i] == rx[i]: continue
            ta, tx = GA.template(i), GX.template(i)
            dh, dr = bytes(ta['hdr']) != bytes(tx['hdr']), bytes(ta['rec'])[4:] != bytes(tx['rec'])[4:]
            if not (dh or dr): continue
            tb = g.template(i)
            if (dh and bytes(tb['hdr']) != bytes(ta['hdr'])) or (dr and bytes(tb['rec'])[4:] != bytes(ta['rec'])[4:]):
                raise SystemExit('REFUSED: existing element %d that Revit rewrites differs from the witness base; nothing written' % i)
            g.replace_existing(i, hdr=remap(tx['hdr']) if dh else None, rec=remap(tx['rec']) if dr else None); carried.append((i, str(tx['cls']), 'hdr' if dh else '', 'rec' if dr else ''))
        print('existing elements carried from the witness', carried)
    print('records staged', list(zip(nids, cls)), 'triple', (eb, eb, eb))
    LG.atomic_commit(g, out, base); print('wrote', out)
