"""c6x-rvtwrite item 4: seed-independent Global/Latest patch for ADDING one structural column (family instance with analytical model). Grammar learnt from Revit 2024's own add on the Snowdon Structural base: two sorted u64 id lists that both contain every existing structural column get count+1 and the new id appended at the end: (a) the structural-column list (all FamilyInstance), (b) the analytical-element registry (FamilyInstance, SWall, Floor, ContFooting, ArcWall). Located through a TEMPLATE column id; anything but exactly these two lists -> AssertionError (refuse, never guess).
usage (offline validation): python3 tools/rvt_column_latest_patch.py BASE.rvt REVIT_COL.rvt TEMPLATE_COLUMN_ID NEW_ID"""
import struct, sys, os
def candidates(raw, tid, ix):
    tb = struct.pack('<Q', tid); n = len(raw); out = []; k = raw.find(tb)
    while k >= 0:
        for j in range(0, 4000):
            s = k - 8 * j
            if s < 4: break
            N = struct.unpack_from('<I', raw, s - 4)[0]
            if N > j and s + 8 * N <= n:
                ids = struct.unpack_from('<%dQ' % N, raw, s)
                if N >= 2 and all(ids[i] < ids[i + 1] for i in range(N - 1)) and all(ix.get(e) is not None for e in ids): out.append((s - 4, N, ids))
        k = raw.find(tb, k + 1)
    return out
def patch(raw, tid, new_id, ix):
    c = candidates(raw, tid, ix)
    assert len(c) == 2, ('analytical id lists not exactly 2', [(o, N) for o, N, _ in c])
    c.sort(); assert all(new_id > ids[-1] for _, _, ids in c), 'new id must exceed list tails'
    assert {ix[e] for e in c[0][2]} == {'FamilyInstance'} and 'SWall' in {ix[e] for e in c[1][2]}, 'list classes do not match the grammar'
    b = bytearray(raw)
    for off, N, _ in sorted(c, reverse=True):
        end = off + 4 + 8 * N; b[end:end] = struct.pack('<Q', new_id); struct.pack_into('<I', b, off, N + 1)
    return bytes(b), [(o, N) for o, N, _ in c]
if __name__ == '__main__':
    WL = os.path.expanduser('~/rvt-research/write-lab'); sys.path[:0] = [WL, os.path.expanduser('~/rvt-research')]; os.environ['RVT_GEOM'] = '1'
    import adiff, rvt_geometry as G
    base, ref, tid, nid = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
    new, ed = patch(adiff.graw(base, 'Global/Latest'), tid, nid, G.file_geometry_index(base))
    print('edits', ed, 'identical to Revit Latest:', new == adiff.graw(ref, 'Global/Latest'))
