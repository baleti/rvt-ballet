"""Rule (a) (c4x-opusyears 2026-11-24): a partition member ends at a record boundary only after a chain terminator, after the last piece of a split
record, at its section end, or when the next record would not fit (LIMIT 131072 B from the member start). Revit-written samples have 0 early ends.

Test (Autodesk samples from the local corpus only): untouched sample partitions have 0 rule-(a) violations; moving the LAST whole record of a member
whose next record fits into the next member (same concatenated bytes, only the cut moves earlier) is flagged at that member."""
import os, sys, glob, bisect
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, '..', 'tools'), os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research')]
import rvt_terminator_check as TC


def test_early_rule():
    import cfb, rvtw, wlpart, framegen
    files = [f for pat in ('2021/*Construction-DefaultMetric.rte', '2020/*rst_basic*.rvt') for f in sorted(glob.glob(os.path.expanduser('~/rvt-research/corpus/' + pat)))]
    if not files: return
    n_moved = 0
    for f in files:
        S = cfb.CFB(open(f, 'rb').read()).streams(); W = TC.id_width(S)
        for pn in sorted(p for p in S if p.startswith('Partitions/')):
            pt = wlpart.Partition(rvtw.Stream(S[pn].data), 12 + W)
            if pt.n < 3: continue
            raws = [bytes(m['raw']) for m in pt.mem]; gl = [len(g) for g in pt.gaps]
            assert TC.early_violations_of_partition(raws, gl, W) == [], (f, pn)
            if n_moved: continue
            offs = [0]
            for r in raws: offs.append(offs[-1] + len(r))
            for a, b in framegen.sections(gl, len(raws)):
                recs, bj = framegen.walk_section2(raws, offs, a, b, W)
                starts = sorted(q + 4 for q, h in recs)
                for k in range(a, b - 2):
                    # a member that starts at a record start and has 2+ records: cut it at its last internal record start (a record boundary, next record fits)
                    inner = [s for s in starts if offs[k] < s < offs[k + 1]]
                    if offs[k] not in starts or len(inner) < 2 or offs[k + 1] not in starts: continue
                    cut = inner[-1] - offs[k]
                    if len(raws[k + 1]) + len(raws[k]) - cut >= 131072: continue
                    mv = raws[:k] + [raws[k][:cut], raws[k][cut:] + raws[k + 1]] + raws[k + 2:]
                    v = TC.early_violations_of_partition(mv, gl, W)
                    if not v: continue      # the moved record was a terminator / split end: not an early end, try another member
                    assert v[0][0] == k and v[0][1] == cut, (f, pn, k, v)
                    n_moved += 1; break
                if n_moved: break
    assert n_moved == 1, n_moved


if __name__ == '__main__':
    test_early_rule(); print('ok')
