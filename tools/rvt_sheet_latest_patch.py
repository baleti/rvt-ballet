"""c6x-rvtwrite item 6: Global/Latest patch for ADDING one empty sheet (grammar from Revit 2024's own ViewSheet.Create on Snowdon Structural): two registries are exact ascending u64 id lists of (a) every view element (DBView*, RbsDbViewSystemNavigator) and (b) every DBDrawing (sheet); each gets count+1 and the new id appended; and the next-sheet-number string (u32 4, UTF-16 'S###') counts up by one (the new sheet's own number record carries the new value). Anything not matching exactly -> AssertionError (refuse).
usage (offline check): python3 tools/rvt_sheet_latest_patch.py BASE.rvt REVIT_SHEET.rvt NEW_VIEW_ID NEW_SHEET_ID"""
import struct, sys, os, re
NUM = re.compile(b'\x04\x00\x00\x00S\x00(\\d)\x00(\\d)\x00(\\d)\x00')
def counter(raw):
    m = list(NUM.finditer(raw)); assert len(m) == 1, ('next sheet number string not unique', len(m)); k = int(''.join(x.decode() for x in m[0].groups())); assert k < 999, 'sheet counter exhausted'
    return m[0].start(), k
VIEW = lambda c: c.startswith('DBView') or c.startswith('RbsDbView')
import rvt_column_latest_patch as C
VCL = {'DBViewPlan', 'DBViewSchedule', 'DBView3d', 'DBViewDrafting', 'DBViewSection', 'DBViewAnonDrafting', 'DBViewProject', 'RbsDbViewSystemNavigator'}
def find_view_list(raw, ix):
    anchor = min(e for e, c in ix.items() if str(c) == 'DBViewDrafting')
    c = [(o, N) for o, N, ids in C.candidates(raw, anchor, ix) if N >= 20 and {str(ix[e]) for e in ids} <= VCL]
    assert len(c) == 1, ('view registry not unique', c); return c[0]
def find_list(raw, ids):
    ids = sorted(ids); pat = struct.pack('<I', len(ids)) + b''.join(struct.pack('<Q', i) for i in ids); k = raw.find(pat); hits = []
    while k >= 0: hits.append(k); k = raw.find(pat, k + 1)
    assert len(hits) == 1, ('registry not unique', len(ids), hits); return hits[0], len(ids)
# c4x-opusadds 2026-11-24 (Revit 2026 witness: ViewSheet.Create on vendor Snowdon HVAC 2026): the sheet registry lists only 68 of the 70
# DBDrawing ids (two non-sheet drawings are left out), and the next-number counter is the 4-char string tagged 0x6a 7a e1 ff (here 'M001'),
# which Revit rewrote to its own choice 'M003': the successor stepped past numbers already used (M002). Used only when the 2024 grammar refuses.
TAGNUM = re.compile(rb'\x04\x00\x00\x00([A-Z])\x00(\d)\x00(\d)\x00(\d)\x00\x6a\x7a\xe1\xff')
def counter2(raw):
    m = list(TAGNUM.finditer(raw)); assert len(m) == 1, ('tagged sheet number counter not unique', len(m))
    return m[0].start(), m[0].group(1).decode() + ''.join(x.decode() for x in m[0].groups()[1:])
def next_number(cur, used):
    p, k = cur[0], int(cur[1:])
    for _ in range(1000):
        k += 1; assert k <= 999, 'sheet counter exhausted'
        if '%s%03d' % (p, k) not in used: return '%s%03d' % (p, k)
def find_sheet_list2(raw, ix):
    dr = sorted(e for e, c in ix.items() if str(c) == 'DBDrawing'); seen = {}
    for e in dr:
        for o, N, ids in C.candidates(raw, e, ix):
            if N >= 10 and all(str(ix[x]) == 'DBDrawing' for x in ids): seen[o] = N
    assert len(seen) == 1, ('sheet registry not unique', sorted(seen.items())); return next(iter(seen.items()))
def patch(raw, ix, new_view, new_sheet, used=None):
    try: return _patch(raw, ix, new_view, new_sheet)
    except AssertionError:
        if used is None: raise
    sheets = [e for e, c in ix.items() if str(c) == 'DBDrawing']
    a = find_view_list(raw, ix); b = find_sheet_list2(raw, ix); assert a[0] != b[0]
    assert new_view < new_sheet and new_sheet > max(sheets)
    for (off, N), nid in ((a, new_view), (b, new_sheet)): assert struct.unpack_from('<Q', raw, off + 4 + 8 * (N - 1))[0] < nid, 'new id must exceed registry tail'
    pos, cur = counter2(raw); nb = bytearray(raw); nb[pos + 4:pos + 12] = next_number(cur, used).encode('utf-16-le')
    for (off, N), nid in sorted([(a, new_view), (b, new_sheet)], reverse=True):
        end = off + 4 + 8 * N; nb[end:end] = struct.pack('<Q', nid); struct.pack_into('<I', nb, off, N + 1)
    return bytes(nb)
def _patch(raw, ix, new_view, new_sheet):
    sheets = [e for e, c in ix.items() if str(c) == 'DBDrawing']
    assert sheets
    a = find_view_list(raw, ix); b = find_list(raw, sheets); assert a[0] != b[0]
    assert new_view < new_sheet and new_sheet > max(sheets)
    for (off, N), nid in ((a, new_view), (b, new_sheet)): assert struct.unpack_from('<Q', raw, off + 4 + 8 * (N - 1))[0] < nid, 'new id must exceed registry tail'
    pos, k = counter(raw); nb = bytearray(raw); nb[pos + 4:pos + 4 + 8] = ('S%03d' % (k + 1)).encode('utf-16-le')
    for (off, N), nid in sorted([(a, new_view), (b, new_sheet)], reverse=True):
        end = off + 4 + 8 * N; nb[end:end] = struct.pack('<Q', nid); struct.pack_into('<I', nb, off, N + 1)
    return bytes(nb)
if __name__ == '__main__':
    WL = os.path.expanduser('~/rvt-research/write-lab'); sys.path[:0] = [WL, os.path.expanduser('~/rvt-research')]; os.environ['RVT_GEOM'] = '1'
    import adiff, rvt_geometry as G
    base, ref, nv, ns = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')); import rvtballet.fastquery as FQ
    new = patch(adiff.graw(base, 'Global/Latest'), G.file_geometry_index(base), nv, ns, used={x['number'] for x in FQ.sheets(base)})
    print('identical to Revit Latest:', new == adiff.graw(ref, 'Global/Latest'))
