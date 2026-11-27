"""c6x-rvtwrite: refuse a clone-based ADD on a base that is not layout-compatible with the Revit-made template. Every 8-byte value in the template records that is an element id of the TEMPLATE file (and below its first new id) must be an element of the SAME class in the base. A foreign base (other model, other year) fails this, a same-origin base (the witness base, or its own add outputs) passes. Conservative: coincidences only cause extra refusals. usage (library): check(base_index, template_index, first_new_id, [records...]) raises AssertionError."""
import struct
def check(bix, tix, first_new, recs):
    bad = []
    for r in recs:
        for i in range(0, len(r) - 7):
            v = struct.unpack_from('<Q', r, i)[0]
            if 0 < v < first_new and v in tix and str(tix[v]) != str(bix.get(v)): bad.append((v, str(tix[v]), str(bix.get(v))))
    assert not bad, ('base is not layout-compatible with the template (id, template class, base class)', sorted(set(bad))[:5], len(set(bad)))
def year_of(path):
    import os, re, sys
    sys.path[:0] = [os.path.expanduser('~/rvt-research/write-lab')]
    import cfb
    t = cfb.CFB(open(path, 'rb').read()).streams()['BasicFileInfo'].data.decode('utf-16-le', 'ignore'); m = re.search(r'(20\d\d)', t); return m.group(1) if m else None
def require_year(base, allowed, what):
    """REFUSE (clean exit, nothing written) unless BASE is a Revit year this ADD was judge-verified on (c6x items 72-81)"""
    y = year_of(base)
    if y not in allowed: raise SystemExit('REFUSED: %s is only judge-verified for Revit %s (this base is %s); nothing written' % (what, '/'.join(allowed), y))
def same_year(base, tf):
    a, b = year_of(base), year_of(tf); assert a and a == b, ('base and template are from different Revit years (or unknown)', a, b)
def _elemtable(path):
    """(rows {id: raw row}, counter) of Global/ElemTable; raises when the table does not parse (count/row width inconsistent)"""
    import os, sys, struct, zlib
    sys.path[:0] = [os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research')]
    import cfb, rvtw
    st = cfb.CFB(open(path, 'rb').read()).streams()['Global/ElemTable']; P = bytes(rvtw.Stream(st.data).payload); i = P.find(rvtw.GZ)
    a = zlib.decompressobj(-15).decompress(P[i + 10:]); n = struct.unpack_from('<I', a, 2)[0]
    RW, W = next(((rw, w) for rw, w in ((28, 4), (40, 8)) if 0 <= len(a) - 6 - rw * n < 64), (None, None))
    if RW is None and len(a) - 6 - 28 * n >= 0: RW, W = 28, 4      # 28-byte rows with a large trailer (real files)
    if RW is None: raise ValueError('ElemTable count %d does not fit the table (%d bytes)' % (n, len(a)))
    rows = {int.from_bytes(a[6 + RW * q:6 + RW * q + W], 'little'): bytes(a[6 + RW * q:6 + RW * (q + 1)]) for q in range(n)}
    if len(rows) != n: raise ValueError('ElemTable has %d duplicate row id(s)' % (n - len(rows)))
    o = len(a) - (8 if W == 4 else 12); c = struct.unpack_from('<I' if W == 4 else '<Q', a, o)[0]      # trailing next-id counter (rvtgen CTR)
    return rows, c


def elemtable_add_bad(base, out):
    """c2x-opusadds 2026-11-27: an ADD output's ElemTable must be the base table plus new rows: no base row gone or changed, no duplicate ids,
    counter >= every row id and never below the base counter. ElemTable-only mutants of Autodesk rst_basic 2023 (row dropped, counter lowered)
    passed the output-only damage gate and the frame check; the full savegate pair gate refuses them but the lab ADD path never ran it."""
    try: ta, ca = _elemtable(base)
    except Exception: return []      # base itself not parseable here: the other gates decide
    try: tb, cb = _elemtable(out)
    except Exception as x: return ['output ElemTable unreadable: %s' % str(x)[:120]]
    bad = []
    gone = sorted(set(ta) - set(tb)); ch = sorted(k for k in set(ta) & set(tb) if ta[k] != tb[k])
    if gone: bad.append('%d base row(s) gone (e.g. %s)' % (len(gone), gone[:3]))
    if ch: bad.append('%d base row(s) changed (e.g. %s)' % (len(ch), ch[:3]))
    if tb and cb < max(tb): bad.append('id counter %d below the largest row id %d' % (cb, max(tb)))
    if cb < ca: bad.append('id counter went down (%d -> %d)' % (ca, cb))
    return bad


def atomic_commit(g, out, base=None):
    """commit to OUT.part, re-read it with the reader, then rename; a crash or failure leaves no OUT and no .part"""
    import os, sys
    sys.path[:0] = [os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research')]; os.environ['RVT_GEOM'] = '1'
    import rvt_geometry as G
    if base is not None and (os.path.realpath(base) == os.path.realpath(out) or (os.path.exists(out) and os.path.samefile(base, out))): raise SystemExit('REFUSED: output is the base file or a link to it (never in place); nothing written')      # was an assert: skipped under python -O (c3x-opusjudge 2026-11-23)
    part = out + '.part'
    if os.path.exists(out) and os.environ.get('RVT_ADD_OVERWRITE') != '1': raise SystemExit('REFUSED: output file already exists, refusing to overwrite it (delete it first or set RVT_ADD_OVERWRITE=1)')
    try:
        g.commit(part); n = len(G.file_geometry_index(part)); assert n > 0, 'written file does not read back'
        if base is not None and os.environ.get('RVT_ADD_PARENTS_FORCE') != '1':      # c3x-opusjudge 2026-11-23: new elements' header parents must exist, no duplicates (Site 2026: Revit silently dropped such a wall); 0 false refusals on 16 VM-PASS ADD outputs + 10 pending level/grid outputs
            _t = os.path.dirname(os.path.abspath(__file__))
            if _t not in sys.path: sys.path.insert(0, _t)
            import rvt_parents_check as _pc
            try: _bad = _pc.check(base, part)[1]
            except Exception as _x: _bad = [(0, 'parents check could not run: %s' % str(_x)[:120])]
            if _bad: raise SystemExit('REFUSED: new element header parents invalid (%s); Revit would drop or reject the element; nothing written' % '; '.join('%d: %s' % b for b in _bad[:3]))
        if os.environ.get('RVT_ADD_DAMAGE_GATE', '1') == '1':      # c2x-opusadds 2026-11-27: the product output gate (savegate damage rules) on every lab ADD output.
            _r = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))      # Carried witness records with a foreign predecessor link passed this guard and were
            if _r not in sys.path: sys.path.insert(0, _r)                         # VM-judged: Revit dropped 4 elements (ar23x) or gave no result (xvport 2023)
            from rvtballet import save as _sv
            try: _sv._refuse_bad_output(open(part, 'rb').read())
            except Exception as _x: raise SystemExit('REFUSED: output fails the product damage gate (%s); nothing written' % str(_x)[:200])
        if base is not None and os.environ.get('RVT_ADD_ETPAIR_GATE', '1') == '1':
            _bad = elemtable_add_bad(base, part)
            if _bad: raise SystemExit('REFUSED: Global/ElemTable is not the base table plus new rows (%s); nothing written' % '; '.join(_bad)[:300])
        os.replace(part, out)
    finally:
        if os.path.exists(part): os.remove(part)
