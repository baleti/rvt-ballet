"""Record-level reverse references: which elements' records (or zone items) contain the W-byte id of X.
Record starts come from the reader's vectorised scan (header_candidates_tagged over every ElemTable id with a valid class tag,
both long and short headers). Raw id hits are mapped to the record that starts last before them. 8-byte ids (2024+) make
accidental hits rare; 4-byte ids (2020-2023) can give false positives, which only widen a candidate superset."""
import bisect
import numpy as np


class RefIndex:
    def __init__(self, g):
        import rvt_scan as S
        self.g = g; m = g.e.m; self.W = W = g.W; bj = bytes(g.bj); self.bj = bj
        ids = np.array(sorted(m.ids), dtype=m.idarr.dtype)
        pos = S.header_candidates_tagged(bj, ids, W, m.etags)
        self.starts = [int(p) for p in pos]
        self.ids = [int.from_bytes(bj[p + 4:p + 4 + W], 'little') for p in self.starts]

    def owners(self, x):
        bj = self.bj; idb = x.to_bytes(self.W, 'little'); out = set(); k = -1
        while True:
            k = bj.find(idb, k + 1)
            if k < 0: break
            j = bisect.bisect_right(self.starts, k - 1) - 1      # a record whose own id is at k starts at k-4
            if j < 0: continue
            if self.starts[j] + 4 == k: continue                  # the record header of x itself (or a zone item of x)
            o = self.ids[j]
            if o != x: out.add(o)
        return out
