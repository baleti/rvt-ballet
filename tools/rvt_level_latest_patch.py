"""c6x-rvtwrite item 2: structural (seed-independent) Global/Latest patch for ADDING one Level, keyed on where the lowest existing Level id sits in the 4 anchor registries. Grammar learnt from Revit's own level adds (Snowdon Structural 2024 pair, write-lab lv2/lv3):
 A: u32 N, N ids (sorted)                       -> N+1, append id
 B: u32 N, entries ..., then 01000000, C        -> N+1, append (id, u32 0) at the end of B, 01000000 kept
 C: u32 M, M ids                                -> M+1, append id
 E0 (28-byte entries id,u32 1,9.0,9.0) precedes D, E2, E3 follow D; each gets one new entry, counts +1 (E3 has none after)
usage: python3 tools/rvt_level_latest_patch.py BASE_LATEST_RAW NEW_LATEST_RAW (offline validation against a Revit-made add; raw = decompressed Global/Latest)"""
import struct, sys, re
u32 = lambda b, o: struct.unpack_from('<I', b, o)[0]
def find_all(b, needle):
    out, k = [], -1
    while True:
        k = b.find(needle, k + 1)
        if k < 0: return out
        out.append(k)
IDW = 8      # element id width in Global/Latest: 8 bytes (Revit 2024+), 4 bytes (Revit 2020-2023; same grammar, Revit 2023 witness level add byte-identical). Set via set_width().
def set_width(w):
    global IDW; assert w in (4, 8), w; IDW = w
def _pid(i): return struct.pack('<Q' if IDW == 8 else '<I', i)
def entry(i): return _pid(i) + struct.pack('<I2d', 1, 9.0, 9.0)
def counter_fallback(raw, names):
    """Facades-style name counter: a UTF-16 string 'PREFIX<digits>' whose prefix is the start of an existing Level name (several other per-category counters exist, e.g. WP5, G000, Section 1). Exactly one match or None."""
    if not names: return None
    ms = []
    for L_ in range(2, 41):
        for m_ in re.finditer(re.escape(struct.pack('<I', L_)) + rb'(?:[\x20-\x7e]\x00){%d}' % (L_ - 1) + rb'[0-9]\x00' + (rb'[\x00-\xff]\x7a\xe1\xff\xff' if IDW == 8 else rb'[\x00-\xff]\x7a\xe1\xff'), raw):
            t = raw[m_.start() + 4:m_.start() + 4 + 2 * L_].decode('utf-16-le'); pre = t.rstrip('0123456789')
            if pre and re.search(r'\d$', t) and any(nm.startswith(pre) for nm in names): ms.append((m_.start(), L_, t))
    ex = [x for x in ms if x[2] in names]    # the counter equal to an existing level name wins (HVAC 2024: 'R2' vs the zero-padded 'M001' counter)
    if len(ex) == 1: return ex[0]
    return ms[0] if len(ms) == 1 else None
def bump_counter(raw, mm, names):
    """-> (pos, delete_len, insert_bytes)"""
    f = counter_fallback(raw, names)
    if f:
        s0, L_, t = f; pre = t.rstrip('0123456789'); k = int(t[len(pre):]) + 1
        while names and pre + str(k) in names: k += 1      # c4x-opusadds 2026-11-23: Revit 2023 rme_basic witness 'Level 2' -> 'Level 4' (Level 3 exists)
        nt = pre + str(k)
        return (s0, 4 + 2 * L_, struct.pack('<I', len(nt)) + nt.encode('utf-16-le'))
    if len(mm) == 1:
        s0 = mm[0].start(); L_ = u32(raw, s0); digs = raw[s0 + 6:s0 + 4 + 2 * L_:2].decode(); nd = str(int(digs) + 1)
        return (s0, 4 + 2 * L_, struct.pack('<I', len(nd) + 1) + 'M'.encode('utf-16-le') + nd.encode('utf-16-le'))
    assert len(mm) == 0, ('name counter record not unique', len(mm))
    f = counter_fallback(raw, names); assert f, ('name counter record not unique', 0)
    s0, L_, t = f; pre = t.rstrip('0123456789'); nt = pre + str(int(t[len(pre):]) + 1)
    return (s0, 4 + 2 * L_, struct.pack('<I', len(nt)) + nt.encode('utf-16-le'))
def patch(raw, levels, new_id, bump_digit=None, dpick=None, names=None):
    """returns (new_raw, edits). levels = sorted existing Level ids. Raises AssertionError when the grammar does not match (refuse, never guess)."""
    n = len(levels); lo = _pid(levels[0]); hits = find_all(raw, lo)
    # A: count n then exactly the sorted level ids
    A = [h for h in hits if u32(raw, h - 4) == n and raw[h:h + IDW * n] == b''.join(_pid(i) for i in levels)]
    assert len(A) == 1, ('registry A not unique', A)
    a = A[0]
    # D: 28-byte entries, count n, later than A
    D = [h for h in hits if h > a and u32(raw, h - 4) == n and all(raw[h + (IDW + 20) * k + IDW:h + (IDW + 20) * k + IDW + 4] == b'\1\0\0\0' for k in range(n)) and struct.unpack_from('<2d', raw, h + IDW + 4) == (9.0, 9.0)]
    if len(D) > 1 and dpick is None:   # several 28-byte registries of the same count (E0/D/E2 can share n): accept only the one choice for which the whole grammar parses
        ok = []
        for k in range(len(D)):
            try: ok.append((k, patch(raw, levels, new_id, bump_digit, dpick=k, names=names)))
            except AssertionError: pass
        assert len(ok) == 1, ('registry D not unique', D, [k for k, _ in ok]); return ok[0][1]
    assert len(D) == 1 or (dpick is not None and 0 <= dpick < len(D)), ('registry D not unique', D); d = D[0 if len(D) == 1 else dpick]
    mid = [h for h in hits if a < h < d - 4 - (IDW + 20) * n - 4] if len(D) > 1 else [h for h in hits if a < h < d]   # E0 (n entries, same level ids) may sit right before D
    assert len(mid) == 2, ('B/C anchors', mid); b_, c = mid
    nb = u32(raw, b_ - 4); assert 0 < nb <= n and raw[c - 8:c - 4] == b'\1\0\0\0', 'B/C grammar'   # B may list fewer entries than levels (Facades 2024: 11 of 13)
    m = u32(raw, c - 4); assert 0 < m < 100000 and raw[c:c + IDW * m].count(lo) == 1
    # E registries: E2, E3 after D, E0 before D
    def er(pos):  # count at pos, entries after
        k = u32(raw, pos); assert 0 < k < 100000, 'E count'
        for j in range(k): assert raw[pos + 4 + (IDW + 20) * j + IDW:pos + 4 + (IDW + 20) * j + IDW + 4] == b'\1\0\0\0' and struct.unpack_from('<2d', raw, pos + 4 + (IDW + 20) * j + IDW + 4) == (9.0, 9.0), 'E entry'
        return k, pos + 4 + (IDW + 20) * k
    k2, e2end = er(d - 4 + 4 + (IDW + 20) * n)          # E2 count follows D's entries
    d_end = d + (IDW + 20) * n; k2, e2end = er(d_end)
    def er_var(pos):  # E3 entries are variable: id u64, n u32, (n+1) doubles (n=1 is the 28-byte standard entry); Electrical 2024 has n up to 6
        k = u32(raw, pos); assert 0 < k < 100000, 'E3 count'; q = pos + 4
        for j in range(k):
            nn = u32(raw, q + IDW); assert 1 <= nn <= 64, 'E3 entry n'; q += IDW + 4 + 8 * (nn + 1)
        return k, q
    try: k3, e3end = er(e2end)
    except AssertionError: k3, e3end = er_var(e2end)
    e0 = None
    for k0 in range(1, 200):
        p = d - 4 - (IDW + 20) * k0 - 4
        if p > 0 and u32(raw, p) == k0:
            try: er(p); e0 = (p, k0); break
            except AssertionError: pass
    assert e0, 'E0 not found'
    p0, k0 = e0; e0end = p0 + 4 + (IDW + 20) * k0; assert e0end == d - 4, 'E0 end != D count'
    # B end = c-8 (entries up to there); C ids end
    ops = []  # (pos, delete_len, insert_bytes) against base
    ops.append((a - 4, 4, struct.pack('<I', n + 1)))
    ops.append((a + IDW * n, 0, _pid(new_id)))
    ops.append((b_ - 4, 4, struct.pack('<I', nb + 1)))
    ops.append((c - 8, 0, _pid(new_id) + struct.pack('<I', 0)))
    ops.append((c - 4, 4, struct.pack('<I', m + 1)))
    ops.append((c + IDW * m, 0, _pid(new_id)))
    ops.append((p0, 4, struct.pack('<I', k0 + 1))); ops.append((e0end, 0, entry(new_id)))
    ops.append((d - 4, 4, struct.pack('<I', n + 1))); ops.append((d_end, 0, entry(new_id)))
    ops.append((d_end, 4, struct.pack('<I', k2 + 1))); ops.append((e2end, 0, entry(new_id)))
    ops.append((e2end, 4, struct.pack('<I', k3 + 1))); ops.append((e3end, 0, entry(new_id)))
    # name counter record: u32 L, 'M' + (L-1) decimal digits (UTF-16), ref; Revit adds 1 to the number (seed 1->2, Snowdon 7->8, 9->10 grows the string)
    mm = [m_ for L_ in range(2, 6) for m_ in re.finditer(struct.pack('<I', L_) + b'M\x00' + rb'(?:[0-9]\x00){%d}' % (L_ - 1) + (rb'[\x00-\xff]\x7a\xe1\xff\xff' if IDW == 8 else rb'[\x00-\xff]\x7a\xe1\xff'), raw)]
    ops.append(bump_counter(raw, mm, names))
    # merge ops sharing a position (delete at pos + insert at pos): insert goes first
    out = bytearray(raw)
    for pos, dl, ins in sorted(ops, key=lambda o: (-o[0], o[1] == 0)):
        out[pos:pos + dl] = ins
    return bytes(out), ops
def patch_v3(raw, levels, new_id, names=None):
    """c4x-opusadds 2026-11-23, learnt from Revit 2023's own Level.Create on Autodesk rme_basic 2023 (byte-equal): A, B, C as in patch();
    then a chain of four registries E0, D, E2, E3 (u32 count + entries: id, u32 nn, nn+1 doubles; counts may be 0 and differ from the level
    count; existing entries carry measured doubles, not 9.0/9.0). D = the second registry, holding exactly the sorted level ids. Each of the
    four gets one standard entry (id, 1, 9.0, 9.0), count + 1. Exactly one chain must parse after C; otherwise AssertionError (refuse)."""
    n = len(levels); lo = _pid(levels[0]); hits = find_all(raw, lo); L = set(levels)
    A = [h for h in hits if u32(raw, h - 4) == n and raw[h:h + IDW * n] == b''.join(_pid(i) for i in levels)]
    assert len(A) == 1, ('registry A not unique', A); a = A[0]
    def reg(q):
        k = u32(raw, q); assert 0 <= k <= 4 * n + 8, 'count'; p = q + 4; ids = []
        for j in range(k):
            i = int.from_bytes(raw[p:p + IDW], 'little'); nn = u32(raw, p + IDW); assert i in L and 1 <= nn <= 64, 'entry'; ids.append(i); p += IDW + 4 + 8 * (nn + 1)
        return k, p, ids
    chains = []
    for h in hits:      # D starts at h (first entry id = lowest level); E0 ends exactly at the D count
        if h <= a or u32(raw, h - 4) != n: continue
        try: kd, dend, dids = reg(h - 4)
        except (AssertionError, struct.error): continue
        if dids != levels: continue
        for k0 in range(1, 4 * n + 9):      # E0: walk back k0 entries is not possible (variable entries): try every E0 start q with q + parse == h - 4
            pass
        starts = [q for q in range(max(0, h - 4 - 4 - (IDW + 4 + 8 * 65) * (4 * n + 8)), h - 4) if u32(raw, q) <= 4 * n + 8]
        e0 = []
        for q in starts:
            try:
                k0, e0end, _ = reg(q)
                if e0end == h - 4 and k0 > 0: e0.append((q, k0))
            except (AssertionError, struct.error): pass
        if len(e0) != 1: continue
        try: k2, e2end, _ = reg(dend); k3, e3end, _ = reg(e2end)
        except (AssertionError, struct.error): continue
        chains.append((e0[0], (h - 4, kd, dend), (dend, k2, e2end), (e2end, k3, e3end)))
    assert len(chains) == 1, ('E0/D/E2/E3 chain not unique', len(chains))
    (p0, k0), (dq, kd, dend), (_, k2, e2end), (_, k3, e3end) = chains[0]
    mid = [h for h in hits if a < h < p0]
    assert len(mid) == 2, ('B/C anchors', mid); b_, c = mid
    nb = u32(raw, b_ - 4); assert 0 < nb <= n and raw[c - 8:c - 4] == b'\1\0\0\0', 'B/C grammar'
    m = u32(raw, c - 4); assert 0 < m < 100000 and raw[c:c + IDW * m].count(lo) == 1
    ops = [(a - 4, 4, struct.pack('<I', n + 1)), (a + IDW * n, 0, _pid(new_id)),
           (b_ - 4, 4, struct.pack('<I', nb + 1)), (c - 8, 0, _pid(new_id) + struct.pack('<I', 0)),
           (c - 4, 4, struct.pack('<I', m + 1)), (c + IDW * m, 0, _pid(new_id)),
           (p0, 4, struct.pack('<I', k0 + 1)), (dq, 0, b''),
           (dq, 4, struct.pack('<I', kd + 1)), (dend, 0, entry(new_id)),
           (dend, 4, struct.pack('<I', k2 + 1)), (e2end, 0, entry(new_id)),
           (e2end, 4, struct.pack('<I', k3 + 1)), (e3end, 0, entry(new_id))]
    ops = [o for o in ops if not (o[1] == 0 and o[2] == b'')]
    ops.append((dq, 0, entry(new_id)))      # E0's new entry sits at E0's end = D's count position
    mm = [m_ for L_ in range(2, 6) for m_ in re.finditer(struct.pack('<I', L_) + b'M\x00' + rb'(?:[0-9]\x00){%d}' % (L_ - 1) + (rb'[\x00-\xff]\x7a\xe1\xff\xff' if IDW == 8 else rb'[\x00-\xff]\x7a\xe1\xff'), raw)]
    ops.append(bump_counter(raw, mm, names))
    out = bytearray(raw)
    for pos, dl, ins in sorted(ops, key=lambda o: (-o[0], o[1] == 0)):
        out[pos:pos + dl] = ins
    return bytes(out), ops

_WIDE = False      # c4x-opusadds 2026-11-24: Revit 2025 Site witness has registry counts n, n-2, n-1, ... (8-byte ids); set True by callers after VM proof
def patch_v2(raw, levels, new_id, names=None):
    """Plumbing 2024 grammar (learnt from a Revit-made pair): A, B, C as in patch(); then four registries R1,R2 (variable entries, count n) and R3,R4 (28-byte entries, count n-1) that each get one new 28-byte entry. Raises AssertionError on any mismatch."""
    n = len(levels); lo = _pid(levels[0]); hits = find_all(raw, lo)
    A = [h for h in hits if u32(raw, h - 4) == n and raw[h:h + IDW * n] == b''.join(_pid(i) for i in levels)]
    assert len(A) == 1, ('registry A not unique', A); a = A[0]
    def var(pos):
        k = u32(raw, pos); assert 0 < k < 100000, 'count'; q = pos + 4
        for j in range(k):
            nn = u32(raw, q + IDW); assert 1 <= nn <= 64, 'entry n'; q += IDW + 4 + 8 * (nn + 1)
        return k, q
    def std(pos):
        k = u32(raw, pos); assert 0 < k < 100000, 'count'
        for j in range(k): assert raw[pos + 4 + (IDW + 20) * j + IDW:pos + 4 + (IDW + 20) * j + IDW + 4] == b'\1\0\0\0' and struct.unpack_from('<2d', raw, pos + 4 + (IDW + 20) * j + IDW + 4) == (9.0, 9.0), 'std entry'
        return k, pos + 4 + (IDW + 20) * k
    cands = []
    for h in hits:
        if h <= a or u32(raw, h - 4) != n: continue
        try:
            k1, e1 = var(h - 4); k2, e2 = var(e1); k3, e3 = var(e2); k4, e4 = var(e3)   # four registries (std or variable entries), counts n or n-1 (Plumbing 2024: n,n,n-1,n-1; HVAC 2024: n,n-1,n-1,n-1)
            assert k1 == n and all((k in (n, n - 1)) if (IDW == 8 and not _WIDE) else (1 <= k <= n) for k in (k2, k3, k4))   # 4-byte ids (Revit 2023 rst witness): counts n, n, n-2, n-2 (two registries omit levels 311/694); exactness is checked against Revit-made pairs
        except (AssertionError, struct.error): continue
        cands.append((h - 4, e1, e2, e3, e4, k1))
    assert len(cands) == 1, ('Plumbing-grammar registries not unique', len(cands))
    r1, e1, e2, e3, e4, k1 = cands[0]; ks = (n, u32(raw, e1), u32(raw, e2), u32(raw, e3))
    mid = [h for h in hits if a < h < r1]
    if _WIDE and len(mid) > 2: mid = mid[:2]      # Site 2025 witness: 4 more first-level-id hits after C (not touched by Revit); B, C are the first two and must pass the grammar below
    assert len(mid) == 2, ('B/C anchors', mid); b_, c = mid
    nb = u32(raw, b_ - 4); assert 0 < nb <= n and raw[c - 8:c - 4] == b'\1\0\0\0', 'B/C grammar'
    m = u32(raw, c - 4); assert 0 < m < 100000 and raw[c:c + IDW * m].count(lo) == 1
    ops = [(a - 4, 4, struct.pack('<I', n + 1)), (a + IDW * n, 0, _pid(new_id)), (b_ - 4, 4, struct.pack('<I', nb + 1)), (c - 8, 0, _pid(new_id) + struct.pack('<I', 0)),
           (c - 4, 4, struct.pack('<I', m + 1)), (c + IDW * m, 0, _pid(new_id))]
    for cnt_pos, end, k in ((r1, e1, ks[0]), (e1, e2, ks[1]), (e2, e3, ks[2]), (e3, e4, ks[3])):
        ops.append((cnt_pos, 4, struct.pack('<I', k + 1))); ops.append((end, 0, entry(new_id)))
    mm = [m_ for L_ in range(2, 6) for m_ in re.finditer(struct.pack('<I', L_) + b'M\x00' + rb'(?:[0-9]\x00){%d}' % (L_ - 1) + (rb'[\x00-\xff]\x7a\xe1\xff\xff' if IDW == 8 else rb'[\x00-\xff]\x7a\xe1\xff'), raw)]
    ops.append(bump_counter(raw, mm, names))
    out = bytearray(raw)
    for pos, dl, ins in sorted(ops, key=lambda o: (-o[0], o[1] == 0)):
        out[pos:pos + dl] = ins
    return bytes(out), ops
if __name__ == '__main__':
    sys.path[:0] = ['~/rvt-research/write-lab', '~/rvt-research']
    import os; os.environ['RVT_GEOM'] = '1'
    import adiff, rvt_geometry as G
    base, after, new = sys.argv[1], sys.argv[2], int(sys.argv[3])
    ix = G.file_geometry_index(base); lv = sorted(e for e, v in ix.items() if str(v) == 'Level')
    B = adiff.graw(base, 'Global/Latest'); A = adiff.graw(after, 'Global/Latest')
    import rvtballet.fastquery as FQ; names = [x['name'] if isinstance(x, dict) else str(x) for x in FQ.levels_grids(base)['levels']]
    try: out, ops = patch(B, lv, new, names=names)
    except AssertionError: out, ops = patch_v2(B, lv, new, names=names)
    print('len', len(B), len(out), len(A))
    diffs = [i for i in range(min(len(out), len(A))) if out[i] != A[i]]
    print('byte diffs vs Revit-made after:', len(diffs), diffs[:10])

def patch_grid(raw, levels, grids, new_id, new_char, grid_names=None, counter_fallback=False):
    """Latest patch for adding one Grid (grammar from Revit's own add, Snowdon Structural 2024 pair c3xgrid, reproduced byte for byte): grid id list (u32 n, n sorted ids) gets the id and n+1; the 50-entry datum list C (found through the lowest level id, as in patch()) gets the id and +1; the one-letter 'last grid name' record (u32 1, letter, ref) becomes new_char."""
    n = len(grids); g0 = _pid(grids[0]); ids = b''.join(_pid(i) for i in grids)
    G = [h for h in find_all(raw, g0) if u32(raw, h - 4) == n and raw[h:h + IDW * n] == ids]
    assert len(G) == 1, ('grid list not unique', G); g = G[0]
    lo = _pid(levels[0]); cs = [h for h in find_all(raw, lo) if raw[h - 8:h - 4] == b'\1\0\0\0' and len(levels) < u32(raw, h - 4) < 100000]
    assert len(cs) == 1, ('C list not unique', cs); c = cs[0]; m = u32(raw, c - 4)
    mm = list(re.finditer(rb'\x01\x00\x00\x00([A-Z])\x00' + (rb'[\x00-\xff]\x7a\xe1\xff\xff' if IDW == 8 else rb'[\x00-\xff]\x7a\xe1\xff'), raw))
    if not mm and grid_names:      # numeric single-character grid names (Revit 2023 rst witness: grids 2-8, Revit names the new one '9'): several 1-char counters exist ('1','1','8'); the grid one holds an existing grid name whose successor is the new name
        mm = [x for x in re.finditer(rb'\x01\x00\x00\x00([0-9])\x00' + (rb'[\x00-\xff]\x7a\xe1\xff\xff' if IDW == 8 else rb'[\x00-\xff]\x7a\xe1\xff'), raw)
              if x.group(1).decode() in grid_names and chr(ord(x.group(1).decode()) + 1) == new_char]
    rep = None
    if not mm and grid_names:      # c4x-opusadds 2026-11-24: multi-character counters (Revit 2021 rme_basic witness: u32 2 + UTF-16 '10' -> '11', same
        # field as the 1-char form). The counter holds an existing grid name whose successor (trailing number + 1, or next letter) is the new
        # name; only SAME-LENGTH successors are supported ('9' -> '10' changes the string length: not witnessed, refused).
        def _succ(t):
            m_ = re.match(r'^(.*?)(\d+)$', t)
            if m_: return m_.group(1) + str(int(m_.group(2)) + 1)
            return t[:-1] + chr(ord(t[-1]) + 1) if t and t[-1].isalpha() else None
        tail = rb'[\x00-\xff]\x7a\xe1\xff' + (rb'\xff' if IDW == 8 else b'')
        cand = []
        for x in re.finditer(rb'([\x01-\x10])\x00\x00\x00((?:[\x20-\x7e]\x00){1,16})' + tail, raw):
            k = x.group(1)[0]; txt = x.group(2).decode('utf-16-le')
            if len(txt) == k and txt in grid_names and _succ(txt) == new_char and len(new_char) == len(txt): cand.append((x.start(2), len(x.group(2))))
        assert cand or counter_fallback, ('grid name counter: no existing-name counter and the 0xb8 counter rule is witnessed only on Revit 2026', 0)
        if not cand:
            # c4x-opusadds 2026-11-24 (Revit 2026 witness on Snowdon HVAC 2026, grids 1-9/A-E/B.1): the grid counter (tag 0xb8 below)
            # held '0', NOT an existing grid name, and Revit wrote the new grid's name '10' into it, count and UTF-16 text together
            # (1 -> 2 chars, +2 bytes), byte-equal to Revit's Latest. Used only when exactly one such counter exists.
            # the byte before 7a e1 tags the counter's kind: 0xb8 = grid name in both Revit 2026 witnesses (Structural 'E', HVAC '0'); 0x68 level
            # elevation, 0x6a sheet number, 0x90, 0xa4 are other counters with the same tail
            allc = [x for x in re.finditer(rb'([\x01-\x10])\x00\x00\x00((?:[\x20-\x7e]\x00){1,16})\xb8\x7a\xe1\xff' + (rb'\xff' if IDW == 8 else b''), raw) if len(x.group(2)) == 2 * x.group(1)[0]]
            assert len(allc) == 1, ('grid name counter not unique', len(allc))
            # only Revit's own choice is accepted: the counter's successor, stepped past names already used (Revit 2026 witnesses: HVAC/Plumbing
            # counter '0' with grids 1-9 -> '10'; Facades counter '5' with word-named grids -> '6')
            _t = allc[0].group(2).decode('utf-16-le'); _seen = set(grid_names)
            for _k in range(1000):
                _t = _succ(_t)
                if _t is None or _t not in _seen: break
            assert _t == new_char, ('grid name counter: Revit would name the new grid %r, not %r (not witnessed)' % (_t, new_char), 0)
            rep = (allc[0].start(1), 4 + len(allc[0].group(2)), struct.pack('<I', len(new_char)) + new_char.encode('utf-16-le'))
        else:
            assert len(cand) == 1, ('grid name counter not unique', len(cand))
            rep = (cand[0][0], cand[0][1], new_char.encode('utf-16-le'))
    if rep is None:
        assert len(mm) == 1, ('grid name counter not unique', len(mm))
        rep = (mm[0].start(1), 1, new_char.encode())
    ops = [(g - 4, 4, struct.pack('<I', n + 1)), (g + IDW * n, 0, _pid(new_id)),
           (c - 4, 4, struct.pack('<I', m + 1)), (c + IDW * m, 0, _pid(new_id)),
           rep]
    out = bytearray(raw)
    for pos, dl, ins in sorted(ops, key=lambda o: (-o[0], o[1] == 0)): out[pos:pos + dl] = ins
    return bytes(out), ops
