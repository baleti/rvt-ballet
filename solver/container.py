"""solver.container (lane core, c3x-opussolvercore): the file as Revit's SAVE sees it. Read-only.

  * streams      every compound-file stream (raw bytes); gzip-framed streams (Global/*, Partitions/*) inflated on demand
  * elemtable    Global/ElemTable rows {id: Row(id, a, f1, f2, raw)}; 28-byte rows (4-byte ids, 2020-2023: id, id, a, f1, f2, 0, link) or 40-byte rows
                 (8-byte ids: id, a, f1, f2, id, -1, 0); the triple is at +8 in both.
                 f1 = the save episode whose LAYER holds the element's newest record (PATTERNS 771 q91); f2 = episode of the last change
  * layers       Partitions/N, bottom first. Each upper layer = one save episode (PATTERNS 659)
  * records      id -> [Rec(layer, off, length, tag, raw)]: every Adler-valid record in the RECORD region of every layer (the ElementHeader
                 chain at the start of each layer is walked and skipped; headers are indexed separately in headers()).
                 Record = A(4) id(W) adler(4) L(4) body(L), adler32 over body.
Decoders: write-lab cfb, rvtw, wlrec, rvt_scan (never our own offsets). Element FIELD decoding lives in solver.model (other lanes).
"""
import os, sys, struct, zlib, re
from collections import namedtuple, Counter

for _p in ('~/rvt-research/write-lab', '~/rvt-research/edit-lab', '~/rvt-research'):
    _p = os.path.expanduser(_p)
    if _p not in sys.path: sys.path.insert(0, _p)
os.environ.setdefault('RVT_GEOM', '1')

Row = namedtuple('Row', 'id a f1 f2 raw')
Rec = namedtuple('Rec', 'layer off length tag raw')
PLAIN = ('BasicFileInfo', 'Contents', 'ProjectInformation', 'TransmissionData')


def inflate(data):
    import rvtw
    try: P = bytes(rvtw.Stream(data).payload)
    except Exception: return None
    i = P.find(rvtw.GZ)
    if i < 0: return None
    try: return zlib.decompressobj(-15).decompress(P[i + 10:])
    except zlib.error: return None


class Container:
    def __init__(self, path):
        import cfb
        self.path = path
        self.cfb = cfb.CFB(open(path, 'rb').read())
        self.raw = {n: bytes(e.data) for n, e in self.cfb.streams().items()}
        self._infl = {}; self._et = None; self._wl = None; self._recs = None; self._hdrs = None

    def names(self): return sorted(self.raw)

    def inflated(self, name):
        if name not in self._infl:
            self._infl[name] = None if name in PLAIN or name.startswith('Partitions/') else inflate(self.raw[name])
        return self._infl[name]

    def year(self):
        b = self.raw.get('BasicFileInfo', b'').decode('utf-16le', 'ignore')
        m = re.search(r'Autodesk Revit (20\d\d)', b) or re.search(r'(20[12]\d)', b)
        return int(m.group(1)) if m else None

    def layers(self):
        return sorted((n for n in self.raw if n.startswith('Partitions/')), key=lambda n: int(n.split('/')[1]))

    # ---------------------------------------------------------------- ElemTable
    def elemtable(self):
        """(rows {id: Row}, W, RW, head bytes, trailer bytes)"""
        if self._et is None:
            a = self.inflated('Global/ElemTable'); n = struct.unpack_from('<I', a, 2)[0]
            RW, W = next(((rw, w) for rw, w in ((28, 4), (40, 8)) if 0 <= len(a) - 6 - rw * n < 64), (None, None))
            if RW is None and len(a) - 6 - 28 * n >= 0: RW, W = 28, 4
            if RW is None: raise ValueError('ElemTable count %d does not fit %d bytes' % (n, len(a)))
            F = '<I' if W == 4 else '<Q'; rows = {}
            for q in range(n):
                r = a[6 + RW * q:6 + RW * (q + 1)]
                i = struct.unpack_from(F, r, 0)[0]; x, f1, f2 = struct.unpack_from('<III', r, 8)      # triple at +8 in both layouts (28-byte: id, id copy, a, f1, f2, 0, link)
                if i in rows: raise ValueError('duplicate ElemTable id %d' % i)
                rows[i] = Row(i, x, f1, f2, bytes(r))
            self._et = (rows, W, RW, bytes(a[:6]), bytes(a[6 + RW * n:]))
        return self._et

    def rows(self): return self.elemtable()[0]
    def idw(self): return self.elemtable()[1]

    # ---------------------------------------------------------------- records
    def wl(self):
        if self._wl is None:
            import wlrec
            self._wl = wlrec.Model(self.path)
        return self._wl

    def _scan(self):
        import numpy as np, rvt_scan
        m = self.wl(); W = m.IDW; rows = self.rows()
        EHT = struct.pack('<H', m.sch.by['ElementHeader'] + 12)
        ids = np.array(sorted(rows), dtype=np.uint32 if W == 4 else np.uint64); hs = 12 + W
        recs = {}; hdrs = {}
        for pn in self.layers():
            if pn not in m.parts: continue
            b = m.parts[pn]['joined']; n = len(b); q = 0
            while q + W + 6 <= n and b[q + W + 4:q + W + 6] == EHT:        # ElementHeader chain (recwalk rule)
                eid = int.from_bytes(b[q:q + W], 'little'); Lh = struct.unpack_from('<I', b, q + W)[0]
                hdrs.setdefault(eid, []).append(Rec(pn, q, W + 4 + Lh, None, bytes(b[q:q + W + 4 + Lh])))
                q += W + 4 + Lh + 4
            start = max(q - 4, 0)
            for i in rvt_scan.header_candidates(b[start:], ids, W):
                i += start
                if i < start or i + hs > n: continue
                L = struct.unpack_from('<I', b, i + 4 + W + 4)[0]
                if not (0 < L < 1 << 27) or i + hs + L > n: continue
                if zlib.adler32(b[i + hs:i + hs + L]) & 0xffffffff != struct.unpack_from('<I', b, i + 4 + W)[0]: continue
                eid = int.from_bytes(b[i + 4:i + 4 + W], 'little')
                recs.setdefault(eid, []).append(Rec(pn, i, hs + L, struct.unpack_from('<H', b, i + hs)[0] if L >= 2 else None, bytes(b[i:i + hs + L])))
        self._recs, self._hdrs = recs, hdrs

    def records(self):
        if self._recs is None: self._scan()
        return self._recs

    def headers(self):
        if self._hdrs is None: self._scan()
        return self._hdrs

    def newest(self, eid):
        r = self.records().get(eid)
        return r[-1] if r else None

    def episode_layers(self):
        """{f1: [(layer, count)]}: which layer holds the newest record of the rows of each f1 episode (rule core.layer_f1)"""
        c = {}
        for i, r in self.rows().items():
            nr = self.newest(i)
            c.setdefault(r.f1, Counter())[nr.layer if nr else None] += 1
        return {k: v.most_common() for k, v in sorted(c.items())}
