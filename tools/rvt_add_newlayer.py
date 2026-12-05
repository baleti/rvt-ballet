#!/usr/bin/env python3
"""rvt_add_newlayer.py BASE X STUB OUT: LAB (c2x-opusadds 2026-12-04, q119/q120). Element ADD in Revit's INCREMENTAL-SAVE layout:
X = Revit's in-place Document.Save of BASE after one API add (tools/rvt_diff_vm.py with RVTDIFF_INPLACE=1). Revit leaves every partition
stream of BASE byte-identical and writes ONE new Partitions/N+1 holding the new records plus superseding copies of the existing elements it
re-saved (old copies stay where they are); their ElemTable rows move to the new episode. This tool rebuilds that layer with our own writer:
  1 BASE + an empty partition stub (STUB '-' = generated from rules, stub_stream(); or a file holding exactly one partition stream < 1 KB)
  2 every record of X's new partition (ascending id = Revit's order) written into it by rvtgen; records longer than a member are cut the way
    Revit cuts them (write-lab wlpart WL_PIECES=1, 131088/131072.../rest, codes 6/7/5); Global/Latest = X's edits replayed with anchors
  3 the stub's own terminator members folded into the member before them (Revit's layout)
  4 episode bookkeeping by tools/rvt_new_episode.py (History, DocumentIncrementTable, BasicFileInfo; new rows EP x3)
  5 rows of existing elements Revit re-pointed get X's triple (only f1/f2 may differ, only to EP)
Refuses (nothing written) unless the result reproduces X's new partition content, ElemTable and Global/Latest byte for byte and passes the
product damage gate. VM: q119 (viewport add, Facades 2025) reads back identical to Revit's own in-place save. Autodesk samples only;
not wired into any product path."""
import os, sys, struct, tempfile, shutil, subprocess
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE), os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research')]
os.environ['RVT_GEOM'] = '1'

def refuse(msg): sys.stderr.write('REFUSED: %s; nothing written\n' % msg); sys.exit(2)

def part_ids(path, pn):
    """ids with a complete, Adler-valid record in partition pn"""
    import numpy as np, zlib, wlrec, adiff
    m = wlrec.Model(path); W = m.IDW; S = wlrec.S
    et = adiff.graw(path, 'Global/ElemTable'); n = struct.unpack_from('<I', et, 2)[0]; RW = 40 if W == 8 else 28; F = '<Q' if W == 8 else '<I'
    ids = np.array([struct.unpack_from(F, et, 6 + RW * k)[0] for k in range(n)], dtype=m.idarr.dtype); b = m.parts[pn]['joined']; got = set(); hs = 12 + W
    for i in S.header_candidates(b, ids, W):
        L = struct.unpack_from('<I', b, i + 4 + W + 4)[0]
        if 0 < L < 1 << 26 and i + hs + L <= len(b) and zlib.adler32(b[i + hs:i + hs + L]) & 0xffffffff == struct.unpack_from('<I', b, i + 4 + W)[0]:
            got.add(int.from_bytes(b[i + 4:i + 4 + W], 'little'))
    return sorted(got & set(ids.tolist()))

def rows(path):
    import adiff, rvtw
    et = adiff.graw(path, 'Global/ElemTable'); n = struct.unpack_from('<I', et, 2)[0]; W = rvtw.elemtable_id_width(et)
    RW = 40 if W == 8 else 28; F = '<Q' if W == 8 else '<I'; d = {}
    for k in range(n): d.setdefault(struct.unpack_from(F, et, 6 + RW * k)[0], bytes(et[6 + RW * k:6 + RW * k + RW]))
    return et, d, RW, F

def stub_stream(base_part_data, W=8):
    """empty partition stream in Revit's stub layout (q121: Revit-saved 2025 /34 stub decoded): an ElementHeader-region terminator member
    (id all ones + 8 zero bytes) and two record-region terminator members (id all ones, 0x01, 11 zero bytes), 32-byte frames with f6 101/102/103,
    and the section-end tail. The only file-dependent word is the per-year format word at payload[8] (2024 0x37b, 2025 0x391, 2026 0x3a3), taken
    from BASE's own partition. Equal to the donor stub after inflate (members, frames, tail) except the compressed sizes; every member is re-deflated
    and every frame re-derived by the build anyway."""
    import rvtw
    st = rvtw.Stream(base_part_data); ver = struct.unpack_from('<I', st.payload, 8)[0]; ones = b'\xff' * W
    # c3x-opusdiag 12-05: the three frame stamp words are per Revit YEAR, not constants (header word 2020 0d70, 2021 0d74, 2022 0de9, 2023 0e4e,
    # 2024 0e7c, 2025 0ed9, 2026 0f28; B = A-7; every Autodesk 2020-2026 sample; the old constants were 2025's, wrong on 2024/2026): A = header word, B = first frame word after member 0, C = section end
    q = st.payload; A = struct.unpack_from('<H', q, 18)[0]; l0 = struct.unpack_from('<I', q, 28)[0] - 8; B = struct.unpack_from('<H', q, 44 + l0)[0]
    k = q.rfind(struct.pack('<H', A) + b'\0' * 16); C = struct.unpack_from('<H', q, k + 18)[0] if k > 0 else None
    if C is None or B != A - 7 or not 0 < C - A < 0x20: raise ValueError('stamp words of the base partition not found (%r %r %r)' % (A, B, C))
    mems = [ones + b'\0' * 8, ones + b'\x01' + b'\0' * 11, ones + b'\x01' + b'\0' * 11]
    gz = b'\x1f\x8b\x08\x00\x00\x00\x00\x00\x00\x0b'; comp = [rvtw.gz_member(m, gz, None) for m in mems]
    def frame(own, x1, nxt, x2, f6, code=4): return struct.pack('<HIHIIIII', B, own, A, code, x1, nxt, x2, f6) + b'\0' * 4
    hdr = struct.pack('<QI', 9, ver) + b'\0' * 6 + struct.pack('<HIIIIII', A, 4, 1, len(comp[0]) + 8, 0, 0x65, 0)
    p = hdr + comp[0] + frame(len(comp[0]) + 8, 1, len(comp[1]) + 8, 0, 0x66) + comp[1] + frame(len(comp[1]) + 8, 1, len(comp[2]) + 8, 0, 0x67) + comp[2]
    p += struct.pack('<HIH', B, len(comp[2]) + 8, A) + b'\0' * 16 + struct.pack('<H', C) + b'\0' * 8 + struct.pack('<I', ver) + b'\0' * 2 + b'\xff' * 4 + b'\0' * 5
    return st.build(p)

def joined(path, pn):
    import cfb, rvtw, wlpart
    p = wlpart.Partition(rvtw.Stream(cfb.CFB(open(path, 'rb').read()).streams()[pn].data), hs=20)
    return b''.join(bytes(m['raw']) for m in p.mem)

def main(base, X, stubf, out):
    import cfb, rvtgen, adiff, wledit
    from genlib2 import restamp
    import rvt_add_replay4 as R4, rvt_layout_guard as LG
    if os.path.exists(out): refuse('output exists')
    if len({os.path.realpath(p) for p in (base, X, out)} | ({os.path.realpath(stubf)} if stubf != '-' else {'-'})) < 4: refuse('inputs and output must be four different files')
    LG.same_year(base, X)
    SB = cfb.CFB(open(base, 'rb').read()).streams(); SX = cfb.CFB(open(X, 'rb').read()).streams()
    pb = sorted((n for n in SB if n.startswith('Partitions/')), key=lambda n: int(n.split('/')[1]))
    px = sorted((n for n in SX if n.startswith('Partitions/')), key=lambda n: int(n.split('/')[1]))
    newp = 'Partitions/%d' % (int(pb[-1].split('/')[1]) + 1)
    if px != pb + [newp]: refuse('X is not BASE plus one new partition %s (BASE %s, X %s)' % (newp, pb, px))
    for n in pb:
        if bytes(SB[n].data) != bytes(SX[n].data): refuse('X changed the existing partition %s (not Revit\'s incremental layout)' % n)
    if stubf == '-': stub = stub_stream(bytes(SB[pb[-1]].data))
    else:
        ss = cfb.CFB(open(stubf, 'rb').read()).streams(); sk = [n for n in ss if n.startswith('Partitions/') and len(ss[n].data) < 1024]
        if len(sk) != 1: refuse('STUB must hold exactly one partition stream under 1 KB (found %s)' % sk)
        stub = bytes(ss[sk[0]].data)
    eb, rb, RW, F = rows(base); ex, rx, _, _ = rows(X)
    GA = rvtgen.Gen(base); first = GA.nextid; newids = sorted(i for i in rx if i not in rb)
    if not newids or newids[0] < first: refuse('new ids of X do not start at or after the base\'s next id %d (%s)' % (first, newids[:8]))
    if newids != list(range(first, first + len(newids))): print('id gap: Revit allocated and discarded ids inside the add (%d new ids span %d..%d); kept as in X' % (len(newids), newids[0], newids[-1]))
    ids = part_ids(X, newp)
    if not set(newids) <= set(ids): refuse('new ids missing from X\'s new partition: %s' % sorted(set(newids) - set(ids))[:8])
    copies = [i for i in ids if i in rb]
    tops = [struct.unpack_from('<3I', rx[i], 8) for i in newids]; EP = tops[0][0]
    if any(t[0] != EP or t[1] != EP or t[2] not in (EP, 0xffffffff) for t in tops): refuse('new rows of X are not (EP,EP,EP|-1): %s' % tops[:4])
    touched = {}
    for i in rb:
        if rx.get(i) == rb[i]: continue
        if i not in rx: refuse('X dropped the row of %d' % i)
        a, b_ = rb[i], rx[i]
        if a[:8] != b_[:8] or a[8:12] != b_[8:12] or a[20:] != b_[20:]: refuse('row of %d changed outside f1/f2' % i)
        f1, f2 = struct.unpack_from('<2I', b_, 12)
        if f1 != EP or f2 not in (EP, struct.unpack_from('<I', a, 16)[0]): refuse('row of %d re-pointed to (%d,%d), not the new episode %d' % (i, f1, f2, EP))
        touched[i] = (f1, f2)
    if not set(touched) <= set(copies): refuse('re-pointed rows without a copy in the new partition: %s' % sorted(set(touched) - set(copies))[:8])
    print('new partition', newp, 'new', len(newids), 'copies', len(copies), 'rows re-pointed', len(touched), 'EP', EP)
    tmp = tempfile.mkdtemp(prefix='.newlayer.', dir=os.path.dirname(os.path.abspath(out)))
    try:
        # 1 stub
        c = cfb.CFB(open(base, 'rb').read())
        tmpl = next(e for e in c.entries if e.type == 2 and c.path(e).lstrip('/') == pb[-1])
        cfb.add_stream(c, 'Partitions', newp.split('/')[1], stub, template=tmpl); s0 = os.path.join(tmp, 's0.rvt'); cfb.write(c, s0)
        # 2 records + Latest
        os.environ['WL_PIECES'] = '1'; os.environ['WL_GROW_LAST'] = '1'; os.environ['RVT_ADD_DAMAGE_GATE'] = '0'      # intermediate only: bookkeeping comes in step 4; the final file is gated below
        g = rvtgen.Gen(s0, part=newp); W = g.W; GX = rvtgen.Gen(X, part=newp)
        for i in ids:
            T = GX.template(i); g.new.append((bytes(T['hdr']), g.stamp(bytes(T['rec'])), restamp(bytes(T['item']), W), i))
            if i not in rb: g.rows.append(bytes(T['row']))
        g.nextid = GX.nextid;      # X's ElemTable counter (covers discarded ids); the final ElemTable must equal X's anyway
        g.itag = GX.template(newids[0])['item'][W + 8:W + 10]
        xa, xx = adiff.graw(base, 'Global/Latest'), adiff.graw(X, 'Global/Latest')
        try:
            anc = R4.anchors(xa, R4.diff_events(xa, xx))
            if R4.apply(xa, anc, lambda b: b) != xx: raise AssertionError('Latest replay onto BASE does not give X')
        except AssertionError as e: refuse(str(e))
        g.latest_edits = [('Latest', lambda raw: R4.apply(raw, anc, lambda b: b))]; g.edits = []
        s1 = os.path.join(tmp, 's1.rvt'); LG.atomic_commit(g, s1, base)
        del os.environ['RVT_ADD_DAMAGE_GATE']
        # 3 fold the stub's terminator members
        e = wledit.Editor(s1); pt = e.part(newp); k = 1
        while k < pt.n:
            m = pt.mem[k]
            if len(m['orig']) <= 24 and len(pt.gaps[k - 1]) == 32 and len(pt.mem[k - 1]['raw']) + len(m['raw']) <= pt.LIMIT:
                p = pt.mem[k - 1]; p['raw'] = bytearray(bytes(p['raw']) + bytes(m['raw'])); p['dirty'] = True; p['delta'] = p.get('delta', 0) + len(m['raw'])
                del pt.mem[k]; del pt.gaps[k - 1]; pt.n -= 1; continue
            k += 1
        s1m = os.path.join(tmp, 's1m.rvt'); e.save(s1m)
        # 4 episode bookkeeping
        s2 = os.path.join(tmp, 's2.rvt')
        r = subprocess.run([sys.executable, os.path.join(HERE, 'rvt_new_episode.py'), base, s1m, s2], capture_output=True, text=True)
        if r.returncode != 0 or not os.path.exists(s2): refuse('rvt_new_episode failed: %s' % (r.stderr or r.stdout)[-300:])
        # 5 re-pointed rows = X's triples
        def et(raw):
            raw = bytearray(raw); n = struct.unpack_from('<I', raw, 2)[0]
            for k_ in range(n):
                o = 6 + RW * k_; i = struct.unpack_from(F, raw, o)[0]
                if i in touched: struct.pack_into('<2I', raw, o + 12, *touched[i])
            return bytes(raw)
        e2 = wledit.Editor(s2); e2.global_edit('Global/ElemTable', et); s3 = os.path.join(tmp, 's3.rvt'); e2.save(s3)
        # checks against X
        if joined(s3, newp) != joined(X, newp): refuse('the rebuilt %s does not hold X\'s records byte for byte' % newp)
        if adiff.graw(s3, 'Global/ElemTable') != ex: refuse('the ElemTable differs from X\'s')
        if adiff.graw(s3, 'Global/Latest') != xx: refuse('Global/Latest differs from X\'s')
        S3 = cfb.CFB(open(s3, 'rb').read()).streams()
        for n in pb:
            if bytes(S3[n].data) != bytes(SB[n].data): refuse('existing partition %s changed' % n)
        from rvtballet import save as _sv
        try: _sv._refuse_bad_output(open(s3, 'rb').read())
        except Exception as x: refuse('output fails the product damage gate (%s)' % str(x)[:200])
        os.replace(s3, out); print('wrote', out)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

if __name__ == '__main__':
    if len(sys.argv) != 5: sys.exit(__doc__)
    main(*sys.argv[1:5])
