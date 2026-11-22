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
    return 8 if 0 <= len(et) - 6 - 40 * n < 32 else 4

def sections(pt):
    """member index ranges [a,b) of each section: a 32-byte gap continues a section, any other gap length ends it"""
    out = []; a = 0
    for k, g in enumerate(pt.gaps):
        if len(g) != 32: out.append((a, k + 1)); a = k + 1
    out.append((a, pt.n)); return out

def walk_section(raws, offs, a, b, W):
    """records as (offset of the A field, header size)  (id field = A + 4) in section [a,b): header chain hsh until the id=-1 terminator, then records hs. Returns [(start, hdr_size)]"""
    hsh = 4 + W + 4; hs = 12 + W
    bj = b''.join(bytes(r) for r in raws[a:b]); base = offs[a]; n = len(bj)
    recs = []; p = -4
    while True:                                   # header chain
        if p + hsh + 4 > n: return recs, bj
        p += hsh + struct.unpack_from('<I', bj, p + hsh - 4)[0]
        if p < 0: continue
        if p + 4 + W > n: return recs, bj
        recs.append((p, hsh))
        if int.from_bytes(bj[p + 4:p + 4 + W], 'little') == (1 << (8 * W)) - 1: break
    q = p + hsh
    while q + hs <= n:                            # record chain
        recs.append((q, hs)); q += hs + struct.unpack_from('<I', bj, q + hs - 4)[0]
    return [(s + base, h) for s, h in recs], bj

def regen(pt, W):
    """expected (f2,f3,f5) per gap index k (frame in front of member k+1) for every 32-byte gap, from payload only"""
    raws = [m['raw'] for m in pt.mem]; offs = pt.offs(); exp = {}
    for a, b in sections(pt):
        recs, _ = walk_section(raws, offs, a, b, W)
        starts = [q + 4 for q, _ in recs]; qs = [q for q, _ in recs]
        for k in range(a, b):
            if k == 0 or k - 1 >= len(pt.gaps) or len(pt.gaps[k - 1]) != 32: continue
            lo, hi = offs[k], offs[k + 1]
            i0 = bisect.bisect_left(starts, lo); i1 = bisect.bisect_left(starts, hi)
            x1 = i1 - i0; x2 = (hi - lo) - sum(h for _, h in recs[i0:i1])
            smid = lo not in starts and k != a; emid = hi not in starts and k != b - 1
            code = 4 if not smid and not emid else 6 if not smid else 7 if emid else 5
            x2 += {6: 4, 5: -4}.get(code, 0)      # measured on 2020/2023 Revit-written pieces: the record's A field (4 bytes) travels with the first piece's X2 and is taken off the last piece's
            exp[k - 1] = (code, x1, x2)
    return exp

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

if __name__ == '__main__':
    for f in sys.argv[1:]:
        t = check(f); print('TOTAL', os.path.basename(f)[:30], dict(t))
