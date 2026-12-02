#!/usr/bin/env python3
"""rvt_frames_regen.py FILE...: frame-layer model of a Revit Partitions stream (c5x-opusdiag 2026-11-22, OPUS: UNIFIED MODEL).

The 32-byte frame between member k and member k+1 of a Partitions stream is rebuilt from
  - the compressed sizes of members k and k+1 (cut points + deflate output),
  - a continuous record-chain walk over the decompressed members of each section (X1, X2, piece code),
  - three carried attributes that are NOT derived from payload: S (per-partition constant), f6 (section class 101/102/103), and section starts.
Fields (u32 x 8):  f0f1 = ((S+7)<<48) + ((comp_k+8)<<16) + S  (64-bit; f1 carries the overflow of comp_k+8 above 65535)
                   f2 = piece code of member k+1: 4 whole, 6 first piece, 7 middle, 5 last piece of a record cut by the 131072/131088 limit
                   f3 = X1 = records whose header starts in member k+1;  f4 = comp_{k+1}+8;  f5 = X2 = raw_{k+1} - sum(header sizes of those records)
                   f6 = carried class stamp;  f7 = 0
Prints per partition and field how many frames the model reproduces byte for byte. Read-only."""
import sys, os, struct, bisect, collections
sys.path.insert(0, os.path.expanduser('~/rvt-research/write-lab'))
import cfb, rvtw, wlpart, zlib

def id_width(S):
    P = rvtw.Stream(S['Global/ElemTable'].data).payload; i = P.find(rvtw.GZ)
    et = zlib.decompressobj(-15).decompress(P[i + 10:]); n = struct.unpack_from('<I', et, 2)[0]
    return rvtw.elemtable_id_width(et)      # 2024+ families carry a 600-byte ElemTable trailer (c3x-opusjudge 262)

def regen4(pt, W):
    """expected (code, X1, X2, f6) per gap index k (frame in front of member k+1), from payload only (core in write-lab/framegen.py, shared with the writer).
    f6 = 101 + chain terminators before the member (c9x-codexfeed 2026-11-27: Revit 2024 VM rejects a wrong f6 on a code-4 frame, CorruptModelException 2/2;
    0 model mismatches on 40 Autodesk originals 2020-2026 and on 627 VM-PASS outputs)"""
    import framegen
    exp = framegen.derive([m['raw'] for m in pt.mem], [len(g) for g in pt.gaps], W)
    return {k: tuple(v[:4]) for k, v in exp.items() if k >= 0}

def regen(pt, W):
    """expected (code, X1, X2) per gap index k (frame in front of member k+1) for every 32-byte gap, from payload only (core in write-lab/framegen.py, shared with the writer)"""
    return {k: v[:3] for k, v in regen4(pt, W).items()}

def check(f, verbose=True):
    c = cfb.CFB(open(f, 'rb').read()); S = c.streams(); W = id_width(S); tot = collections.Counter()
    for n, e in S.items():
        if not n.startswith('Partitions/'): continue
        pt = wlpart.Partition(rvtw.Stream(e.data), 12 + W)
        if pt.n < 2: continue
        exp = regen(pt, W); comp = lambda m: m['end'] - m['pos']
        st = collections.Counter(u[0] & 0xffff for u in (struct.unpack('<8I', bytes(g)) for g in pt.gaps if len(g) == 32))
        if not st: continue
        Sv = st.most_common(1)[0][0]; cnt = collections.Counter()
        for k, g in enumerate(pt.gaps):
            if len(g) != 32: continue
            u = struct.unpack('<8I', bytes(g)); cnt['frames'] += 1
            v64 = ((Sv + 7) << 48) + ((comp(pt.mem[k]) + 8) << 16) + Sv
            cnt['f0f1'] += (u[0] | u[1] << 32) == v64
            cnt['f4'] += u[4] == comp(pt.mem[k + 1]) + 8
            cnt['f7'] += u[7] == 0
            if k in exp:
                cnt['f2'] += u[2] == exp[k][0]; cnt['f3'] += u[3] == exp[k][1]; cnt['f5'] += u[5] == exp[k][2]
                cnt['all_but_f6'] += (u[0] | u[1] << 32) == v64 and u[4] == comp(pt.mem[k + 1]) + 8 and u[7] == 0 and u[2:4] == (exp[k][0], exp[k][1]) and u[5] == exp[k][2]
                if verbose and not (u[2] == exp[k][0] and u[3] == exp[k][1] and u[5] == exp[k][2]) and cnt['shown'] < 3:
                    cnt['shown'] += 1; print('   mismatch %s gap %d: file code/X1/X2 %s model %s' % (n, k, (u[2], u[3], u[5]), exp[k]))
        if verbose: print('%s %s W=%d members %d %s' % (os.path.basename(f)[:22], n, W, pt.n, dict(cnt)))
        for kk, vv in cnt.items(): tot[kk] += vv
    return tot

def stream_mismatches(n, data, W):
    """mismatches of ONE Partitions stream (name n, raw stream bytes, id width W); [] for tiny non-record partitions"""
    pt = wlpart.Partition(rvtw.Stream(data), 12 + W); out = []
    if pt.n <= 3: return out
    for k, m4 in regen4(pt, W).items():
        u = struct.unpack('<8I', bytes(pt.gaps[k])); got = (u[2], u[3], u[5]); m = m4[:3]
        if got != m and not (m[0] == 5 and got[0] == 5 and got[2] == m[2]): out.append((n, k, got, m))
        elif u[6] != m4[3]: out.append((n, k, ('f6', u[6]), ('f6', m4[3])))      # stale frame stamp (see regen4)
    return out

def mismatches(f):
    """[(partition, gap, file (code,X1,X2), model (code,X1,X2))] for record-bearing partitions (>3 members). Tolerated: X1 of a last piece (code 5): Revit VM passed fp_fixF1 with a wrong one."""
    c = cfb.CFB(open(f, 'rb').read()); S = c.streams(); W = id_width(S); out = []
    for n, e in S.items():
        if not n.startswith('Partitions/'): continue
        pt = wlpart.Partition(rvtw.Stream(e.data), 12 + W)
        if pt.n <= 3: continue
        for k, m4 in regen4(pt, W).items():
            u = struct.unpack('<8I', bytes(pt.gaps[k])); got = (u[2], u[3], u[5]); m = m4[:3]
            if got != m and not (m[0] == 5 and got[0] == 5 and got[2] == m[2]): out.append((n, k, got, m))
            elif u[6] != m4[3]: out.append((n, k, ('f6', u[6]), ('f6', m4[3])))      # stale frame stamp (see regen4)
    return out

if __name__ == '__main__':
    for f in sys.argv[1:]:
        t = check(f); print('TOTAL', os.path.basename(f)[:30], dict(t))
