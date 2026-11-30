"""c6x-rvtwrite: refuse a clone-based ADD on a base that is not layout-compatible with the Revit-made template. Every 8-byte value in the template records that is an element id of the TEMPLATE file (and below its first new id) must be an element of the SAME class in the base. A foreign base (other model, other year) fails this, a same-origin base (the witness base, or its own add outputs) passes. Conservative: coincidences only cause extra refusals. usage (library): check(base_index, template_index, first_new_id, [records...]) raises AssertionError."""
import struct
def check(bix, tix, first_new, recs):
    bad = []
    for r in recs:
        for i in range(0, len(r) - 7):
            v = struct.unpack_from('<Q', r, i)[0]
            if 0 < v < first_new and v in tix and str(tix[v]) != str(bix.get(v)): bad.append((v, str(tix[v]), str(bix.get(v))))
    assert not bad, ('base is not layout-compatible with the template (id, template class, base class)', sorted(set(bad))[:5], len(set(bad)))
def phase_swap_refusal(blobs, cls_of, old=7019, new=64113, W=8):
    """c4x-opusadds 2026-11-29: genlib.setphase replaces EVERY occurrence of id `old` (the write-lab seed's 'Phase 3') by `new` in the
    generated records. On another project an element with id `old` that is not a Phase (a level, a type, a view) would have its
    references silently rewritten. Returns a refusal message, or None when the swap cannot touch a foreign reference:
    `old` absent from all template blobs, or `old` is a Phase in the base (cls_of(old) == 'Phase')."""
    pat = old.to_bytes(W, 'little')
    if not any(pat in bytes(b) for b in blobs): return None
    c = cls_of(old)
    if c == 'Phase': return None
    return 'REFUSED: the template records reference element %d (%s in this base); the generator would rewrite it to %d (write-lab phase swap); nothing written' % (old, c or 'not an element', new)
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


def _latest_unknown(path, known):
    """members of Global/Latest id lists ([count u32][ascending ids], >= 3 ids, first id known; 8- then 4-byte ids, as savegate latest_ids) not in KNOWN"""
    import os, sys, struct, zlib
    sys.path[:0] = [os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research')]
    import cfb, rvtw
    S = cfb.CFB(open(path, 'rb').read()).streams()
    if 'Global/Latest' not in S: return set()
    P = bytes(rvtw.Stream(S['Global/Latest'].data).payload); i = P.find(rvtw.GZ)
    if i < 0: return set()
    raw = zlib.decompressobj(-15).decompress(P[i + 10:]); n = len(raw); out = set()
    for W, ch in ((8, 'Q'), (4, 'I')):
        k = 0; found = 0
        while k + 4 + 3 * W <= n:
            c = struct.unpack_from('<I', raw, k)[0]
            if 3 <= c <= 60000 and k + 4 + W * c <= n and struct.unpack_from('<' + ch, raw, k + 4)[0] in known:
                ids = struct.unpack_from('<%d%s' % (c, ch), raw, k + 4)
                if ids[-1] < 1 << 40 and all(x < y for x, y in zip(ids, ids[1:])): out.update((W, x) for x in ids if x not in known); found += 1; k += 4 + W * c; continue
            k += 1
        if found >= 20: break
    return out


def latest_add_bad(base, out):
    """c2x-opusadds 2026-11-27: an ADD output's Global/Latest id lists may not gain ids that are not ElemTable rows (dangling registration; savegate's
    product rule latest_ids, here with the ElemTable as the id set so it needs no reader dump). A one-id Latest mutant of rst_basic 2023 passed the
    output-only damage gate and the frame check. 0 hits on 26 VM-judged lab ADD builds (2021-2023 rst_basic, 2025/2026 Structural)."""
    try: ka = set(_elemtable(base)[0]); ua = _latest_unknown(base, ka)
    except Exception: return []
    try: ub = _latest_unknown(out, set(_elemtable(out)[0]))
    except Exception as x: return ['output Global/Latest or ElemTable unreadable: %s' % str(x)[:120]]
    new = sorted(x for _, x in ub - ua)
    return ['%d id(s) in Global/Latest id lists are not elements (e.g. %s)' % (len(new), new[:3])] if new else []


ADD_STREAMS = ('Global/ElemTable', 'Global/Latest')      # + Partitions/*: the only streams a VM-passed lab ADD changes


def frozen_add_bad(base, out):
    """c2x-opusadds 2026-11-27: a lab ADD may change only Global/ElemTable, Global/Latest and Partitions/* (measured on ~60 VM-judged lab ADD
    builds, 2020-2023 rst_basic, 2023 Arch, 2025/2026 Structural: no other stream ever differs). Global/History or DocumentIncrementTable
    edits that disagree with the element set make Revit refuse the file (c5x-opusdiag cases25), and no gate pinned the other streams here."""
    import os, sys
    sys.path[:0] = [os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research')]
    import cfb
    try: a = {k: bytes(v.data) for k, v in cfb.CFB(open(base, 'rb').read()).streams().items()}
    except Exception: return []
    try: b = {k: bytes(v.data) for k, v in cfb.CFB(open(out, 'rb').read()).streams().items()}
    except Exception as x: return ['output container unreadable: %s' % str(x)[:120]]
    ch = sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k) and k not in ADD_STREAMS and not k.startswith('Partitions/'))
    return ['%d stream(s) outside ElemTable/Latest/Partitions changed: %s' % (len(ch), ', '.join(ch[:6]))] if ch else []


import time as _time; _T0_NS = _time.time_ns()      # import time ~ process start of every lab ADD tool
def atomic_commit(g, out, base=None):
    """commit to OUT.part, re-read it with the reader, then rename; a crash or failure leaves no OUT and no .part"""
    import os, sys
    sys.path[:0] = [os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research')]; os.environ['RVT_GEOM'] = '1'
    import rvt_geometry as G
    if base is not None and (os.path.realpath(base) == os.path.realpath(out) or (os.path.exists(out) and os.path.samefile(base, out))): raise SystemExit('REFUSED: output is the base file or a link to it (never in place); nothing written')      # was an assert: skipped under python -O (c3x-opusjudge 2026-11-23)
    if base is not None:      # c2x-opusadds 2026-11-27: 7 of the 11 lab ADD tools had no workshared refusal (only replay4/sheet_gen4/level_gen4/grid_gen4 checked); fail closed for all here
        _r = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        if _r not in sys.path: sys.path.insert(0, _r)
        from rvtballet.save import worksharing_state as _wst
        try: _ws = _wst(open(base, 'rb').read())
        except Exception as _x: _ws = 'unreadable (%s)' % str(_x)[:60]
        if not (_ws or '').startswith('Not enabled'): raise SystemExit('REFUSED: workshared model (%r): ADD would lack worksets/central bookkeeping; nothing written' % (_ws,))
    import tempfile as _tf      # c3x-opusdiag 11-28: unique build name beside the output (a fixed out+'.part' was deleted by the finally clause even when it was a user file or a concurrent run's build)
    _fd, part = _tf.mkstemp(prefix='.' + os.path.basename(out) + '.', suffix='.part', dir=os.path.dirname(os.path.abspath(out))); os.close(_fd)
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
        if base is not None and os.environ.get('RVT_ADD_LATEST_GATE', '1') == '1':
            _bad = latest_add_bad(base, part)
            if _bad: raise SystemExit('REFUSED: dangling Global/Latest registration (%s); nothing written' % '; '.join(_bad)[:300])
        if base is not None and os.environ.get('RVT_ADD_FROZEN_GATE', '1') == '1':
            _bad = frozen_add_bad(base, part)
            if _bad: raise SystemExit('REFUSED: the ADD changed a stream no verified ADD changes (%s); nothing written' % '; '.join(_bad)[:300])
        if base is not None:      # c1x-rvtadd 229: the lab tools read the base several times; a base rewritten after this process started (Revit save, sync, another tool) would give an output built from two versions
            try: _bm = os.stat(base).st_mtime_ns
            except OSError as _x: raise SystemExit('REFUSED: the input file vanished while the ADD was being built (%s); nothing written' % _x)
            if _bm > _T0_NS: raise SystemExit('REFUSED: the input file was modified after this ADD started (mtime newer than process start); output removed, nothing written. Retry on a stable copy.')
        if os.path.dirname(os.path.abspath(__file__)) not in sys.path: sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import rvt_publish as _pb      # c3x-opusdiag 11-28: never replace an output created during the build
        try: _pb.publish_new(part, out, overwrite=os.environ.get('RVT_ADD_OVERWRITE') == '1')
        except _pb.OutputExists: raise SystemExit('REFUSED: output file %s appeared while building; not overwritten' % out)
    finally:
        if os.path.exists(part): os.remove(part)
