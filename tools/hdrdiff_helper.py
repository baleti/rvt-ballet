"""c1x-rvtadd item 170: header changes Revit makes to EXISTING elements when a floor is added (floor id inserted in the id list of overlapping RoomElem headers).
changed_headers(base, template, new_ids, FT, G2) -> {existing id: new header bytes} in OUR id space; raises AssertionError for any other kind of header change."""
import sys, os, struct
for p in ('~/rvt-research/write-lab', '~/rvt-research'): sys.path.insert(0, os.path.expanduser(p))
import wledit
def hdrs(path):
    m = wledit.Editor(path).m; W = m.IDW; EHT = struct.pack('<H', m.sch.by['ElementHeader'] + 12); out = {}
    for pn, p in m.parts.items():
        bj = p['joined']; n = len(bj); q = 0
        while q + W + 6 <= n and bj[q + W + 4:q + W + 6] == EHT:
            i = int.from_bytes(bj[q:q + W], 'little'); Lh = struct.unpack_from('<I', bj, q + W)[0]
            out[i] = bytes(bj[q:q + W + 4 + Lh]); q += W + 4 + Lh + 4
    return out
def changed_headers(base, tf, tmpl_fid, fid, W=8):
    a, b = hdrs(base), hdrs(tf); res = {}; tb = struct.pack('<Q', tmpl_fid)
    for i in sorted(set(a) & set(b)):
        if a[i] == b[i]: continue
        x, y = a[i], b[i]
        pos = [k for k in range(W + 4, len(y) - 7) if y[k:k + 8] == tb]
        if not pos: continue    # differs only through Revit's own save rewrite (unsaved base): not a floor registration
        if len(y) != len(x) + 8 or len(pos) != 1: raise AssertionError('header %d changed in an unrecognised way' % i)
        p = pos[0]; y2 = y[:p] + y[p + 8:]
        d = [k for k in range(len(x)) if x[k] != y2[k] and not W <= k < W + 4]
        if not d or d[-1] - d[0] > 3 or y2[d[0]] != x[d[0]] + 1 and not (len(d) > 1): raise AssertionError('header %d count change not recognised' % i)
        if int.from_bytes(y2[d[0]:d[0] + 4], 'little') != int.from_bytes(x[d[0]:d[0] + 4], 'little') + 1: raise AssertionError('header %d: not a +1 count' % i)
        o = bytearray(x[:p] + struct.pack('<Q', fid) + x[p:]); o[d[0]:d[0] + 4] = y2[d[0]:d[0] + 4]
        struct.pack_into('<I', o, W, len(o) - W - 4); res[i] = bytes(o)
    return res
