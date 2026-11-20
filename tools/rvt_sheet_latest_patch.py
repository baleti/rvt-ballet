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
def patch(raw, ix, new_view, new_sheet):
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
    new = patch(adiff.graw(base, 'Global/Latest'), G.file_geometry_index(base), nv, ns)
    print('identical to Revit Latest:', new == adiff.graw(ref, 'Global/Latest'))
