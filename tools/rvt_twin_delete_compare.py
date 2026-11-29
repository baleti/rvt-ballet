#!/usr/bin/env python3
"""rvt_twin_delete_compare.py TWIN_DIR EID[,EID...]: apply our delete of EID to TWIN_DIR/base.* and compare the CHANGED SETS with Revit's TWIN_DIR/after.*
(c7x-opusmoves 2026-11-28). Headers: every header of the edited partition, read straight from the partition bytes (contiguous [id][Lh][..] run),
compared byte for byte; records: decoded fields (rvt_xcache) compared as text. Reports removed-set equality, elements Revit changed that we did not,
elements we changed that Revit did not, and elements both changed with different bytes/fields. Uses the current env (RVTBALLET_* opt-ins).
Exit 0 = all equal."""
import os, sys, glob, struct, tempfile
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, R)
for p in ('~/rvt-research', '~/rvt-research/write-lab', '~/rvt-research/edit-lab'): sys.path.insert(0, os.path.expanduser(p))
os.environ.setdefault('RVTBALLET_EDIT_BACKEND', 'rvtedit'); os.environ.setdefault('RVT_GEOM', '1')
from rvtballet import edit
import rvtedit, rvt_xcache


def headers(path, pn=None):
    g = rvtedit.Edit(path).g; W = g.W; bj = g.bj; q = 0; out = {}
    while bj[q + W + 4:q + W + 6] == g.EHT:
        L = struct.unpack_from('<I', bj, q + W)[0]; out[int.from_bytes(bj[q:q + W], 'little')] = bytes(bj[q:q + W + 4 + L]); q += W + 4 + L + 4
    return out, g.pn


def fields(path):
    return {int(k[0]): str(r.get('fields')) for k, r in rvt_xcache.get_x_ro(path)['recs'].items()}


def main(D, eid):
    D = D.rstrip('/') + '/'; base = glob.glob(D + 'base.*')[0]; after = glob.glob(D + 'after.*')[0]; ext = os.path.splitext(base)[1]
    out, gone = edit.apply_full(open(base, 'rb').read(), [edit.validate_op({'op': 'delete', 'eid': e}) for e in (eid if isinstance(eid, list) else [eid])])
    o = tempfile.mktemp(suffix=ext, prefix='twdel-'); open(o, 'wb').write(out)
    try:
        hb, pn = headers(base); ha, _ = headers(after); ho, _ = headers(o)
        fb, fa, fo = fields(base), fields(after), fields(o)
    finally: os.remove(o)
    rv = sorted(set(fb) - set(fa)); ok = sorted(gone) == rv
    print('removed: ours %d revit %d %s' % (len(gone), len(rv), 'EQUAL' if ok else 'DIFFER ours-only %s revit-only %s' % (sorted(set(gone) - set(rv))[:10], sorted(set(rv) - set(gone))[:10])))
    bad = 0
    for kind, B, A, O, skip in (('header', hb, ha, ho, 4 + 0), ('record', fb, fa, fo, 0)):
        surv = [i for i in B if i in A and i in O]
        cr = {i for i in surv if B[i] != A[i]}; co = {i for i in surv if B[i] != O[i]}
        both_diff = sorted(i for i in cr & co if A[i] != O[i])
        print('%s (partition %s): revit changed %d, ours %d; revit-only %s; ours-only %s; both but different %s' % (kind, pn if kind == 'header' else 'all', len(cr), len(co), sorted(cr - co)[:12], sorted(co - cr)[:12], both_diff[:12]))
        bad += len(cr ^ co) + len(both_diff)
    print('OK' if ok and not bad else 'MISMATCH'); return 0 if ok and not bad else 1


if __name__ == '__main__': sys.exit(main(sys.argv[1], [int(x) for x in sys.argv[2].split(',')]))      # EID or EID1,EID2,... (deleted in that order, one save)
