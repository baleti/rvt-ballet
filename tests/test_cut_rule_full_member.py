"""Rule (c) (c4x-opusyears 2026-11-23): a partition member that ends INSIDE a record is FULL: its raw length is one of
rvt_terminator_check.FULL[W] (4-byte ids: 131072/131080/131084, 8-byte ids: 131072/131088). Measured on 68 Autodesk samples
2017-2026: 2384 mid-record member ends, no other size.

Test (Autodesk samples from the local corpus only): every untouched sample partition has 0 rule-(c) violations; moving the last
100 bytes of a full mid-record member into the next member (same concatenated bytes, only the cut moves) is flagged at exactly
that member."""
import os, sys, glob
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, '..', 'tools'), os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research')]
import rvt_terminator_check as TC


def _cases():
    for pat in ('2021/*Construction-DefaultMetric.rte', '2020/*rst_basic*.rvt', '2024/*'):
        for f in sorted(glob.glob(os.path.expanduser('~/rvt-research/corpus/' + pat))):
            if f.endswith(('.rvt', '.rte')) and os.path.getsize(f) < 40e6: yield f; break


def test_cut_rule():
    import cfb, rvtw, wlpart, bisect
    import framegen
    n_files = n_moved = 0
    for f in _cases():
        S = cfb.CFB(open(f, 'rb').read()).streams(); W = TC.id_width(S); n_files += 1
        for pn in sorted(p for p in S if p.startswith('Partitions/')):
            pt = wlpart.Partition(rvtw.Stream(S[pn].data), 12 + W)
            if pt.n < 2: continue
            raws = [bytes(m['raw']) for m in pt.mem]; gl = [len(g) for g in pt.gaps]
            assert TC.cut_violations_of_partition(raws, gl, W) == [], (f, pn)
            if n_moved: continue
            offs = [0]
            for r in raws: offs.append(offs[-1] + len(r))
            for a, b in framegen.sections(gl, len(raws)):
                recs, bj = framegen.walk_section2(raws, offs, a, b, W); st = [q + 4 for q, h in recs]
                for j in range(len(st) - 1):
                    k = bisect.bisect_right(offs, st[j]) - 1
                    if k + 1 < b and offs[k + 1] < st[j + 1] and offs[k + 1] - 100 > st[j]:      # member k ends mid-record and the record starts > 100 B before the end
                        mv = raws[:k] + [raws[k][:-100], raws[k][-100:] + raws[k + 1]] + raws[k + 2:]
                        v = TC.cut_violations_of_partition(mv, gl, W)
                        assert (k, st[j], len(raws[k]) - 100) in v and all(x[0] in (k, k + 1) for x in v), (f, pn, k, v)      # the grown next member may also be flagged when it still ends mid-record
                        n_moved += 1; break
                if n_moved: break
    assert n_files >= 2 and n_moved == 1, (n_files, n_moved)


if __name__ == '__main__':
    test_cut_rule(); print('ok')
