"""rvt_linkadd_build.py: all non-partition streams of a Revit link-INSTANCE add, composed from the pure helpers (offline research, NOT wired to a save path).
Self test: python3 rvt_linkadd_build.py BEFORE.rvt AFTER.rvt  (la_a1 -> la_a2: new instance 1542987 + CopyWatchProperties 1542988 on existing type)
Result 2026-11-20: ElemTable, Global/History byte exact; Latest exact except two counter bytes at fixed offsets 3694359/3694393 (0x38->0x39, handled here when the offsets are given);
DocumentIncrementTable exact except the clock word. TransmissionData is unchanged for an instance-only add. The 3 partition records + partition renumber are NOT done."""
import sys, os
for p in ('~/pubprep/rvt-ballet/tools', '~/src/rvt-extract/tools', '~/rvt-research'): sys.path.insert(0, os.path.expanduser(p))
import rvt_linkadd_streams as L, rvt_incr_append as R
def instance_add(el, latest, incr, hist, prev_inst, prev_cw, new_inst, new_cw, inc_value, ctr_offsets, clock, guid):
    el = L.elemtable_append(el, [(new_inst, inc_value, inc_value), (new_cw, inc_value, 0xffffffff)])
    latest, h1 = L.latest_append_after_tail(latest, prev_inst, new_inst); latest, h2 = L.latest_append_after_tail(latest, prev_cw, new_cw)
    if (h1, h2) != (3, 1): raise ValueError('expected 3+1 id lists, got %d+%d' % (h1, h2))
    latest = bytearray(latest)
    for o in ctr_offsets: latest[o] += 1
    return el, bytes(latest), R.increment_append(incr, 2, clock), R.history_append(hist, guid)
if __name__ == '__main__':
    import olefile, rvtfmt
    g = lambda f, s: rvtfmt.inflate_stream(olefile.OleFileIO(f).openstream(s).read())[1]
    a, b = sys.argv[1:3]
    r = instance_add(g(a, 'Global/ElemTable'), g(a, 'Global/Latest'), g(a, 'Global/DocumentIncrementTable'), g(a, 'Global/History'), 1542985, 1542986, 1542987, 1542988, 1100, (3694359, 3694393), 0, g(b, 'Global/History')[938:954])
    for name, got, s in zip(('ElemTable', 'Latest', 'DocumentIncrementTable', 'History'), r, ('Global/ElemTable', 'Global/Latest', 'Global/DocumentIncrementTable', 'Global/History')):
        want = g(b, s); d = [i for i in range(min(len(got), len(want))) if got[i] != want[i]]
        print(name, 'EXACT' if got == want else 'len %d/%d, %d byte diffs at %s' % (len(got), len(want), len(d), d[:8]))
