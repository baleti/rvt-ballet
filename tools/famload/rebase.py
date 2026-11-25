"""rebase.py: context-anchored hunks of a Revit-made byte delta A->B, applied onto C (same stream of another base). Research."""
import difflib, struct
def hunks(a, b, ctx=64, key=24, look=65536, idrange=None):
    raw = _hunks(a, b, ctx, key, look)
    return _widen(a, b, raw, ctx, idrange) if idrange else [h[:5] for h in raw]
def _widen(a, b, raw, ctx, idrange):
    """c6x-opusfams 2026-11-25: a byte-minimal hunk can cut an id in two (witness 1544406 = d6 90 17 00 .. with its high bytes matched as context), so remap_ids never sees it and the WITNESS id lands in the target (cad25t Latest). Widen a hunk only as far as needed so every witness-block id (lo..hi) touching it lies wholly inside ins (blanket padding pulls base-only bytes into the replaced span and loses the anchor)."""
    lo, hi, w = idrange; F = '<Q' if w == 8 else '<I'; W = []
    def hit(k): return 0 <= k and k + w <= len(b) and lo <= struct.unpack_from(F, b, k)[0] <= hi
    for (i1, i2, ins, pre, post, j1) in raw:
        j2 = j1 + len(ins); p1 = max([j1 - k for k in range(j1 - w + 1, j1) if hit(k) and k + w > j1] + [0]); p2 = max([k + w - j2 for k in range(max(j1 - w + 1, j2 - w + 1), j2) if hit(k) and k + w > j2] + [0])
        p1 = min(p1, i1); p2 = min(p2, len(a) - i2)
        n = [i1 - p1, i2 + p2, j1 - p1, j2 + p2]
        if W and n[0] <= W[-1][1]:
            if W[-1][3] - n[2] != W[-1][1] - n[0]: raise ValueError('widen: inconsistent overlap')
            W[-1][1] = max(W[-1][1], n[1]); W[-1][3] = max(W[-1][3], n[3])
        else: W.append(n)
    return [(i1, i2, b[j1:j2], a[max(0, i1 - ctx):i1], a[i2:i2 + ctx]) for (i1, i2, j1, j2) in W]
def _hunks(a, b, ctx=64, key=24, look=65536):
    """fast resync walk: equal runs are skipped, at a mismatch the next `key` bytes of a are searched in b (and b in a) to resync"""
    out = []; i = j = 0
    while i < len(a) and j < len(b):
        if a[i] == b[j]:
            k = 0
            while i + k < len(a) and j + k < len(b) and a[i + k] == b[j + k]: k += 1
            i += k; j += k; continue
        best = None
        for d in range(0, look):
            p = b.find(a[i + d:i + d + key], j, j + look) if i + d + key <= len(a) else -1      # a[i:i+d] replaced by b[j:p]
            if p >= 0 and (best is None or d + (p - j) < best[0] + best[1]): best = (d, p - j)
            q = a.find(b[j + d:j + d + key], i, i + look) if j + d + key <= len(b) else -1
            if q >= 0 and (best is None or (q - i) + d < best[0] + best[1]): best = (q - i, d)
            if best is not None and best[0] + best[1] <= d: break
        if best is None and (len(a) - i < look or len(b) - j < look): out.append((i, len(a), b[j:], a[max(0, i - ctx):i], b'', j)); return out
        if best is None: raise ValueError('resync lost at %d/%d' % (i, j))
        di, dj = best; out.append((i, i + di, b[j:j + dj], a[max(0, i - ctx):i], a[i + di:i + di + ctx], j)); i += di; j += dj
    if i < len(a) or j < len(b): out.append((i, len(a), b[j:], a[max(0, i - ctx):i], b'', j))
    return out
def remap_ids(buf, lo, hi, delta, w=8):
    """shift every aligned-or-not u64 value in [lo,hi] by delta (new ids of the witness -> target's free range)"""
    b = bytearray(buf); F = '<Q' if w == 8 else '<I'; n = 0
    for k in range(0, len(b) - w + 1):
        v = struct.unpack_from(F, b, k)[0]
        if lo <= v <= hi: struct.pack_into(F, b, k, v + delta); n += 1
    return bytes(b), n
def apply(c, hk, lo, hi, delta, w=8, win=1 << 16, a=None):
    """apply hunks to c: anchor = (tail of before-context, head of after-context), tried from 64 down to 6 bytes; nearest unique candidate to the running offset"""
    out = bytearray(); pos = 0; rep = []; shift = 0
    if a is not None and a == c:      # identical stream on witness base and target: hunks apply at their exact offsets (no context anchoring; zero-filled context is ambiguous)
        for i1, i2, ins, pre, post in hk:
            ins_m, n = remap_ids(ins, lo, hi, delta, w); out += c[pos:i1]; out += ins_m; pos = i2; rep.append(('exact', i1, 0, i2 - i1, len(ins_m), n))
        out += c[pos:]; return bytes(out), rep
    for i1, i2, ins, pre, post in hk:
        pre_m = remap_ids(pre, lo, hi, delta, w)[0]; post_m = remap_ids(post, lo, hi, delta, w)[0]; ins_m, n = remap_ids(ins, lo, hi, delta, w)
        guess = i1 + shift; got = None
        for L in (64, 48, 32, 24, 16, 12, 8, 6):
            pr, po = pre_m[-L:] if L <= len(pre_m) else pre_m, post_m[:L]
            if len(pr) < 4 and len(po) < 4: continue
            cands = []; j = max(pos, guess - win - len(pr))
            while True:
                j = c.find(pr, j, guess + win + len(pr))
                if j < 0: break
                st = j + len(pr)
                if c[st + (i2 - i1): st + (i2 - i1) + len(po)] == po: cands.append(st)
                j += 1
            if not cands: continue
            cands.sort(key=lambda x: abs(x - guess))
            if len(cands) == 1 or abs(cands[1] - guess) > 4 * abs(cands[0] - guess) + 64: got = (cands[0], L); break
        if got is None: rep.append(('NOANCHOR', i1, i2 - i1, len(ins))); return None, rep
        st, L = got; out += c[pos:st]; out += ins_m; pos = st + (i2 - i1); shift = st - i1
        same = a is None or c[st:st + (i2 - i1)] == remap_ids(a[i1:i2], lo, hi, delta, w)[0]
        rep.append(('ok' if same else 'OLDDIFF', i1, st - i1, i2 - i1, len(ins_m), n, L, (a[i1:i2].hex()[:16] if a else ''), c[st:st + (i2 - i1)].hex()[:16], ins_m.hex()[:16]))
    out += c[pos:]
    return bytes(out), rep
