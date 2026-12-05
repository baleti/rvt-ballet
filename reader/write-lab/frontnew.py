"""c4x-rvtdiff 387: the writers put a new ElementHeader and record at the FRONT of the chains. When the base already carries its own new elements
at the front (a Revit-made file, or an earlier writer add) Revit pairs headers and records by position and silently mispairs bounding boxes
(VM 374 / 384). Revit's own order puts the new ones after them. front_new_count(bj, W) -> number of leading headers whose ids all exceed every other id."""
import struct

def header_ids(bj, W, limit=2000000):
    ids = []; p = 0
    while len(ids) < limit and p + W + 4 <= len(bj):
        i = int.from_bytes(bj[p:p + W], 'little')
        if i == (1 << (8 * W)) - 1: break
        L = struct.unpack_from('<I', bj, p + W)[0]
        if L > len(bj): break
        ids.append(i); p += W + 4 + L + 4
    return ids

def lead(ids):
    suf = [0] * (len(ids) + 1)
    for k in range(len(ids) - 1, -1, -1): suf[k] = max(suf[k + 1], ids[k])
    mn = 1 << 80
    for n in range(1, len(ids)):
        mn = min(mn, ids[n - 1])
        if mn > suf[n]: return n
    return 0

def front_new_count(bj, W): return lead(header_ids(bj, W))

def item_order_mis(bj, W, hids=None):
    """c4x-opusadds 2026-11-30 q139: the serialized-dummy item zone is a positional chain too. Revit keeps it in header-chain order
    (witness ch25f floor.rvt); q129 ch3 had items [new,old] under headers [old,new] and Revit swapped the two floors' geometry.
    Item = id(W) u32 u32(L=2) tag(2). The tag is inferred as the most common one among items whose id is a header id.
    Returns [] or [(item index, item id, its header rank, previous item id, its header rank)] for the first out-of-order item."""
    import re
    from collections import Counter
    hids = header_ids(bj, W) if hids is None else hids
    rank = {i: k for k, i in enumerate(hids)}
    hits = []
    for mo in re.finditer(b'\x02\x00\x00\x00', bj):
        j = mo.start(); k = j - (W + 4)
        if k < 0 or j + 6 > len(bj): continue
        i = int.from_bytes(bj[k:k + W], 'little')
        if i in rank: hits.append((i, bytes(bj[j + 4:j + 6])))
    if not hits: return []
    tag = Counter(t for _, t in hits).most_common(1)[0][0]
    # walk the chain from a tagged item; a byte search also hits stray '02000000'+tag inside other data (Revit witness: id 0 at
    # offset 18322 of the header zone), so the zone start is the first hit whose walk yields >= 3 items (else the longest walk)
    def _walk(p):
        seq = []
        while p + W + 10 <= len(bj):
            i = int.from_bytes(bj[p:p + W], 'little'); L = struct.unpack_from('<I', bj, p + W + 4)[0]
            if i not in rank or L > 1 << 20: break
            if bj[p + W + 8:p + W + 10] == tag: seq.append(i)
            p += W + 8 + L + 4
        return seq
    seq = []
    for mo in re.finditer(b'\x02\x00\x00\x00' + re.escape(tag), bj):
        k = mo.start() - (W + 4)
        if k < 0 or int.from_bytes(bj[k:k + W], 'little') not in rank: continue
        s2 = _walk(k)
        if len(s2) > len(seq): seq = s2
        if len(seq) >= 3: break
    item_order_mis.walked = len(seq)
    for n in range(1, len(seq)):
        if rank[seq[n]] < rank[seq[n - 1]]: return [(n, seq[n], rank[seq[n]], seq[n - 1], rank[seq[n - 1]])]
    return []
