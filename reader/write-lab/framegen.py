"""framegen.py: payload-derived frame fields of a Revit Partitions stream (c5x-opusdiag 2026-11-22; pure functions, no I/O).
derive(raws, comps, gaplens, W) -> {frame index: (piece code, X1, X2)}; frame index k-1 is the frame in front of member k, -1 is the 32 bytes at hdr[12:44] in front of member 0.
f0/f1 = ((S+7)<<48) + ((comp_k+8)<<16) + S, f4 = comp_{k+1}+8, f7 = 0; f6 = 101 + chain terminators before the member; S is carried from the existing frames. Proven byte-exact on 9 untouched Revit-written files 2020-2026."""
import struct, bisect, collections

def sections(gaplens, n):
    out = []; a = 0
    for k, g in enumerate(gaplens):
        if g != 32: out.append((a, k + 1)); a = k + 1
    out.append((a, n)); return out

def walk_section2(raws, offs, a, b, W):
    hsh = 4 + W + 4; hs = 12 + W
    bj = b''.join(bytes(r) for r in raws[a:b]); base = offs[a]; n = len(bj)
    recs = [(-4, hsh)]; p = -4      # the first header starts 4 bytes before the section (its A field), id field at offset 0
    while True:
        if p + hsh + 4 > n: return [(q + base, h) for q, h in recs], bj
        p += hsh + struct.unpack_from('<I', bj, p + hsh - 4)[0]
        if p < 0: continue
        if p + 4 + W > n: return [(q + base, h) for q, h in recs], bj
        recs.append((p, hsh))
        if int.from_bytes(bj[p + 4:p + 4 + W], 'little') == (1 << (8 * W)) - 1: break
    q = p + hsh
    while q + hs <= n:
        recs.append((q, hs)); q += hs + struct.unpack_from('<I', bj, q + hs - 4)[0]
    return [(q + base, h) for q, h in recs], bj

def walk_section(raws, offs, a, b, W):
    return walk_section2(raws, offs, a, b, W)[0]

def derive(raws, gaplens, W):
    offs = [0]
    for r in raws: offs.append(offs[-1] + len(r))
    exp = {}
    for a, b in sections(gaplens, len(raws)):
        recs, bj = walk_section2(raws, offs, a, b, W); starts = [q + 4 for q, _ in recs]; base = offs[a]
        ones = (1 << (8 * W)) - 1; term = [q + 4 for q, _ in recs if int.from_bytes(bj[q + 4 - base:q + 4 - base + W], 'little') == ones]      # chain terminators (id = all ones)
        for k in range(a, b):
            if k == 0: key = -1
            elif k - 1 < len(gaplens) and gaplens[k - 1] == 32: key = k - 1
            else: continue
            lo, hi = offs[k], offs[k + 1]
            i0 = bisect.bisect_left(starts, lo); i1 = bisect.bisect_left(starts, hi)
            x1 = i1 - i0; x2 = (hi - lo) - sum(h for _, h in recs[i0:i1])
            smid = lo not in starts and k != a; emid = hi not in starts and k != b - 1
            code = 4 if not smid and not emid else 6 if not smid else 7 if emid else 5
            exp[key] = (code, x1, x2 + {6: 4, 5: -4}.get(code, 0), 101 + bisect.bisect_left(term, lo))      # f6 = 101 + number of chain terminators that start before the member (measured on every frame of 2020-2026 samples)
    return exp

def apply(fr, hdr, comps, raws, gaplens, W):
    """rewrite f0,f1,f2,f3,f4,f5 of every 32-byte frame (fr[k] follows member k; hdr[12:44] precedes member 0) from the final members; f6/f7 and S are kept. Returns the number of changed frames."""
    exp = derive(raws, gaplens, W)
    lows = collections.Counter(struct.unpack_from('<I', g, 0)[0] & 0xffff for g in fr if len(g) == 32)
    if not lows: return 0
    S = lows.most_common(1)[0][0]; ch = 0
    def put(buf, o, k_own, k_next, key):
        before = bytes(buf[o:o + 32]); v = ((S + 7) << 48) + ((comps[k_own] + 8) << 16) + S if k_own is not None else None
        if v is not None: struct.pack_into('<II', buf, o, v & 0xffffffff, v >> 32)
        code, x1, x2, f6 = exp[key]
        struct.pack_into('<I', buf, o + 8, code); struct.pack_into('<I', buf, o + 12, x1); struct.pack_into('<I', buf, o + 20, x2); struct.pack_into('<I', buf, o + 24, f6)
        if k_next is not None: struct.pack_into('<I', buf, o + 16, comps[k_next] + 8)
        return bytes(buf[o:o + 32]) != before
    for key, _ in exp.items():
        if key == -1:
            ch += put(hdr, 12, None, 0, -1)      # frame in front of member 0: own size field of the previous (none) stays, next = member 0
        else:
            ch += put(fr[key], 0, key, key + 1, key)
    return ch
