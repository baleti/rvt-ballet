#!/usr/bin/env python3
"""rvt_new_episode.py BEFORE.rvt EDITED.rvt OUT.rvt: LAB/EXPERIMENT. Give an edit made by our writer (EDITED, derived from BEFORE) Revit's 'new episode'
bookkeeping, as decoded from 28 Revit-made base->after pairs (RVT-PATTERNS.md): ElemTable triples (new row = EP x3; touched row B,C := EP), History (+17 B),
DocumentIncrementTable (tools/rvt_dit_episode.py), BasicFileInfo (tools/rvt_bfi_episode.py), Contents (tools/rvt_contents_episode.py).
EP = the DIT top record's epB in BEFORE. Writes OUT only. Autodesk samples / synthetic only. Not wired into any product save path; output is UNVERIFIED until a Revit VM open."""
import os, sys, struct, time, uuid
H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, H)
for p in ('~/rvt-research/write-lab', '~/rvt-research/edit-lab', '~/rvt-research'): sys.path.insert(0, os.path.expanduser(p))
import adiff, wledit
import rvt_dit_episode as D, rvt_bfi_episode as B, rvt_contents_episode as C
def hist_next(raw, EP, guid):
    """Global/History for a new episode: u32 at 14 + 1; after the (0x0a66, EP) field, EP+1 + the episode GUID + 0x28 are inserted (17 B)."""
    raw = bytearray(raw); struct.pack_into('<I', raw, 14, struct.unpack_from('<I', raw, 14)[0] + 1)      # u32, not one byte (a low byte 0xff must carry)
    pat = b'\x66\x0a\x00\x00' + struct.pack('<I', EP); k = bytes(raw).find(pat)
    assert k >= 0, 'History episode field not found'
    k += 4; raw[k:k+4] = struct.pack('<I', EP + 1) + guid.bytes_le + b'\x28'
    return bytes(raw)
def _top_nelem(x):
    """element count (rest[5]) of the newest DIT record (newest epB, then newest save)"""
    U = struct.Struct('<I'); best = None
    for r in D._recs(x):
        nw = D._name_words(U.unpack_from(x, r + 12)[0]); rest = struct.unpack_from('<18I', x, r + 12 + 4 * nw)
        k = (rest[1], rest[4])
        if best is None or k > best[0]: best = (k, rest[5])
    return best[1]
def _multi26_guard(before):
    """c3x-opusdiag 2026-11-29 (queue 101): on Revit 2026 seeds with several partition streams only the full rename-up set
    (EP_RENAME_NEWEST=1 + EP_BUMP_F1_FROM) on a seed with 3+ partitions has opened (VM cases94/95, Electrical). Every partial set is
    CorruptModel (VM cases103: rename only, bump without rename, rename without bump, plain) and the full set on a 2-partition seed
    gives 107 unusable families (VM cases97/102, Facades). Refuse those before writing anything; EP_LAB_UNSAFE=1 for VM ablations only."""
    if os.environ.get('EP_LAB_UNSAFE') == '1': return
    import cfb, re
    S = cfb.CFB(open(before, 'rb').read()).streams()
    m = re.search(r'(20[12]\d)', bytes(S['BasicFileInfo'].data).decode('utf-16le', 'ignore')) if 'BasicFileInfo' in S else None
    if m is None: sys.exit('REFUSED: cannot read the Revit version of BEFORE (BasicFileInfo)')
    np_ = sum(1 for n in S if n.startswith('Partitions/'))
    if int(m.group(1)) < 2026 or np_ <= 1: return
    if not (os.environ.get('EP_RENAME_NEWEST') == '1' and os.environ.get('EP_BUMP_F1_FROM')):
        sys.exit('REFUSED: Revit 2026 file with %d partition streams: only the full rename-up set (EP_RENAME_NEWEST=1 + EP_BUMP_F1_FROM) has opened in Revit; partial sets were CorruptModel (VM cases103)' % np_)
    if np_ == 2:
        sys.exit('REFUSED: Revit 2026 file with 2 partition streams: Revit merges them on save; the rename-up layout opened with 107 unusable families (VM cases97/102)')
def main(before, edited, out):
    if os.path.realpath(out) in (os.path.realpath(before), os.path.realpath(edited)): sys.exit('REFUSED: output equals an input')
    _multi26_guard(before)
    dit0 = adiff.graw(before, 'Global/DocumentIncrementTable')
    EP = D.top_epb(dit0)
    et0 = adiff.graw(before, 'Global/ElemTable'); n0 = struct.unpack_from('<I', et0, 2)[0]
    import rvtw
    W = rvtw.elemtable_id_width(et0); RW = 40 if W == 8 else 28; IDF = '<Q' if W == 8 else '<I'      # 2020-2023: 4-byte ids, 28-byte rows, triple at +8 too (Revit 2023 twin q106)
    old = {struct.unpack_from(IDF, et0, 6 + RW * k)[0]: et0[6 + RW * k:6 + RW * k + RW] for k in range(n0)}
    ed = wledit.Editor(edited)
    st = {}
    def et(raw):
        raw = bytearray(raw); n = struct.unpack_from('<I', raw, 2)[0]; st['rows'] = n; st['new'] = st['chg'] = 0
        for k in range(n):
            o = 6 + RW * k; i = struct.unpack_from(IDF, raw, o)[0]
            if i not in old:      # c2x-opusadds 12-03: keep a 0xffffffff third field (Revit's span-arrow marker; Revit's chained floor witness keeps it on the new row: (1061,1061,ffffffff))
                c = struct.unpack_from('<I', raw, o + 16)[0]; struct.pack_into('<3I', raw, o + 8, EP, EP, c if c == 0xffffffff else EP); st['new'] += 1
            elif os.environ.get('EP_BUMP_F1_FROM') and struct.unpack_from('<I', raw, o + 12)[0] == int(os.environ['EP_BUMP_F1_FROM']) and bytes(raw[o:o+RW]) == old[i]:      # LAB c3x-opusdiag 11-28: Revit 2026 twin re-points f1 of every element of the renamed newest partition (1260 -> 1261, 2705 rows; f0/f2 kept)
                struct.pack_into('<I', raw, o + 12, EP); st['chg'] += 1
            elif str(i) in os.environ.get('EP_TOUCH', '').split(','):      # experiment: rows Revit touched without a content diff in OUR edit (B := EP)
                a, _, c = struct.unpack_from('<3I', raw, o + 8); struct.pack_into('<3I', raw, o + 8, a, EP, c)
            elif bytes(raw[o:o+RW]) != old[i]:
                a = struct.unpack_from('<I', raw, o + 8)[0]; struct.pack_into('<3I', raw, o + 8, a, EP, EP); st['chg'] += 1
        return bytes(raw)
    hist = lambda raw: hist_next(raw, EP, EPG)
    drows = [0]
    EPG = uuid.uuid4()      # ONE new episode GUID: History and BasicFileInfo must carry the same one (Revit-made files do; c4x 2026-11-11 offline finding)
    only_rename = bool(os.environ.get('EP_ONLY_RENAME'))      # experiment: partition rename alone
    et_only = bool(os.environ.get('EP_ET_ONLY'))      # experiment: only the ElemTable triples (new row = EP x3), nothing else (no rename: it was harmful, c4x 2026-11-09)
    c = ed.m.c; S = c.streams()
    if et_only:
        ed.global_edit('Global/ElemTable', et); ed.save(out); print('OK (ElemTable only) EP=%d new=%d chg=%d' % (EP, st['new'], st['chg'])); return
    if not only_rename:
        ed.global_edit('Global/ElemTable', et)
        drows[0] = st['rows'] - n0
        if os.environ.get('EP_SKIP_HIST') != '1': ed.global_edit('Global/History', hist)      # EP_SKIP_*: single-variable VM ablations only (c3x-opusdiag 11-28, 2026 CorruptModel)
        # c3x-opusdiag 2026-11-28: a save that ADDS a partition stream has its own DIT shape (both 2025 Revit twins reproduced byte-exact):
        # newest record = empty stub (0 elements, Electrical /34) -> superseded as dit_next with count = elements of the new partition;
        # otherwise (HVAC, no stub) -> dit_next_newpart (existing records untouched, one record inserted). The old path (dit_next with the
        # row delta) wrote the new episode with the OLD partition's element count: VM cases83 abl25 CorruptModel 'too many elements missing'.
        before_parts = set(n for n in wledit.Editor(before).m.c.streams() if n.startswith('Partitions/'))
        added = sorted(n for n in S if n.startswith('Partitions/') and n not in before_parts)
        if os.environ.get('EP_SKIP_DIT') == '1': pass
        elif added and os.environ.get('EP_NEWPART_DIT', '1') == '1':
            if len(added) != 1: sys.exit('REFUSED: %d partition streams added (%s); one is modelled' % (len(added), added))
            nelem = struct.unpack_from('<I', bytes(S[added[0]].data), 14)[0]; now_ = int(os.environ.get('EP_TIME') or time.time()); usr = os.environ.get('EP_DIT_USER') or 'User'
            def _dit(x):
                stub = D.top_counters(x) is not None and _top_nelem(x) == 0
                print('DIT new partition %s: %d elements, %s' % (added[0], nelem, 'stub superseded' if stub else 'record inserted'))
                if W == 4:      # c3x-opusdiag 2026-11-30: Revit 2023 in-place twin (q106): counters 6+13 kept, tail byte 0; no 2020-2023 stub-supersede twin exists
                    if stub: sys.exit('REFUSED: 2020-2023 file whose newest DIT record is an empty stub: not modelled')
                    return D.dit_next_newpart(x, now_, nelem, newname=usr, keep=(6, 13), tail=b'\x00')
                return D.dit_next(x, now_, nelem, newname=usr) if stub else D.dit_next_newpart(x, now_, nelem, newname=usr)
            ed.global_edit('Global/DocumentIncrementTable', _dit)
        else:
                ed.global_edit('Global/DocumentIncrementTable', lambda x: D.dit_next(x, int(os.environ.get('EP_TIME') or time.time()), int(os.environ.get('EP_DIT_COUNT') or drows[0]), old_key=int(os.environ.get('EP_OLDKEY') or 0), newname=os.environ.get('EP_DIT_USER') or None))      # EP_OLDKEY: lab, new-partition saves
    parts = [n for n in S if n.startswith('Partitions/')]
    if os.environ.get('EP_RENAME_NEWEST') == '1' and len(parts) > 1:      # LAB (c3x-opusdiag 11-28): Revit 2026 twin renames the newest of several partitions up by one (/41 content -> /42)
        parts = [max(parts, key=lambda n: int(n.split('/')[1]))]
    if len(parts) == 1 and not os.environ.get('EP_NO_RENAME'):      # Revit renames the single partition stream to old+1 on every save (42->43, 21->22; = DIT save counter)
        e = S[parts[0]]; new = str(int(parts[0].split('/')[1]) + 1)
        raw = bytearray(e.raw); nb = new.encode('utf-16le') + b'\0\0'
        raw[0:64] = nb + b'\0' * (64 - len(nb)); raw[64:66] = struct.pack('<H', len(nb)); e.raw = bytes(raw); e.name = new
        print('partition stream renamed %s -> Partitions/%s' % (parts[0], new))
    if only_rename: ed.save(out); print('OK (rename only)'); return
    bfi = bytes(S['BasicFileInfo'].data); order = []
    for m in B.GUID.finditer(bfi):
        if m.group(0) not in order and m.group(0) != B.ZERO: order.append(m.group(0))
    if os.environ.get('EP_SKIP_BFI') != '1': S['BasicFileInfo'].data, _ = B.bfi_next(bfi, [str(EPG) for _ in order])
    if os.environ.get('EP_CONTENTS'):      # VM z_c3 2026-11-12: Revit opens a file whose Contents is the OLD one; every rewrite of Contents tried so far (padded z_c, compact z_c2/y8) is rejected, so leave it alone by default
        S['Contents'].data = C.contents_next(bytes(S['Contents'].data), D.top_counters(dit0))
    ed.save(out)
    print('OK EP=%d rows %d->%d new=%d changed=%d' % (EP, n0, st['rows'], st['new'], st['chg']))
if __name__ == '__main__':
    if len(sys.argv) != 4: sys.exit(__doc__)
    main(*sys.argv[1:4])
