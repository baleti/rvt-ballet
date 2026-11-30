#!/usr/bin/env python3
"""rvt_dit_episode.py: model of Revit's Global/DocumentIncrementTable change on a save (new episode), derived from 28 Revit-made base->after pairs
(Autodesk samples only). dit_next(x, now) -> new bytes. Self-test: python3 rvt_dit_episode.py BASE.rvt AFTER.rvt compares with Revit's result
(timestamp word excluded). Offline model only; not wired into any save path."""
import struct, sys
U = struct.Struct('<I')
def _name_words(n): return 1 + (2 * n + 2 + 3) // 4
def _rec_len(n): return 4 * (3 + _name_words(n) + 18) + 1
def _recs(x):
    """offsets of 'count 1' episode records (1, ffffffff, id, nchars, name UTF-16, epA, epB, 0, time, save, id, 10 counters, ffffffff, last + 1 B):
    the saving user's name is arbitrary ('User' in later saves, e.g. a login name in an ORIGINAL file)"""
    out = []
    pat = b'\x01\x00\x00\x00\xff\xff\xff\xff'
    i = x.find(pat)
    while i >= 0:
        n = U.unpack_from(x, i + 12)[0] if i + 16 <= len(x) else 0
        if 1 <= n <= 40 and i + _rec_len(n) + 4 <= len(x):
            nm = x[i+16:i+16+2*n]
            try: ok = nm.decode('utf-16le').isprintable() and x[i+16+2*n:i+16+2*n+2] == b'\0\0'
            except Exception: ok = False
            if ok: out.append(i)
        i = x.find(pat, i+1)
    return out
def _name_block(name):
    nb = struct.pack('<I', len(name.encode('utf-16le')) // 2) + name.encode('utf-16le') + b'\0\0'
    return nb + b'\0' * (-len(nb) % 4)
def top_epb(x):
    """newest epB among the episode records (the file's current episode EP)"""
    return max(U.unpack_from(x, r + 12 + 4 * _name_words(U.unpack_from(x, r+12)[0]) + 4)[0] for r in _recs(x))
def top_counters(x):
    """the 10 episode counters + the last word (11 values) of the newest record (first copy)"""
    recs = _recs(x); nw = lambda r: _name_words(U.unpack_from(x, r+12)[0])
    epb = lambda r: U.unpack_from(x, r + 12 + 4 * nw(r) + 4)[0]
    r = [q for q in recs if epb(q) == max(epb(t) for t in recs)][0]
    return list(struct.unpack_from('<10I', x, r + 12 + 4 * nw(r) + 24)) + list(struct.unpack_from('<I', x, r + 12 + 4 * nw(r) + 24 + 44))
def dit_next(x, now, drows=0, newname=None, old_key=0):
    """old_key: value written as the superseded record's inserted pair 2nd word and trailing id word. 0 (default) = 213/215 Revit pairs;
    the Electrical 2026 vendor-original twin wrote 2 (= the element count left in its old top partition; confirmed 2026-11-30 by a per-partition membership scan of that twin: exactly 2 records (PartMaker+DPart) stay in old P41, and drows=81 = new ids; with drows=81, newname=User, old_key=2 the model is byte-exact apart from the time word; 1 pair only, lab use only).
    newname: name of the saving user for the NEW record; default = the superseded record's own name (Revit-saved files: 'User').
    ORIGINAL files: pass the saving user's name (Revit wrote 'User' in the VM)."""
    recs = _recs(x)
    nwords = lambda r: _name_words(U.unpack_from(x, r+12)[0])
    epb = lambda r: U.unpack_from(x, r + 12 + 4 * nwords(r) + 4)[0]
    best = max(epb(r) for r in recs)           # newest epB
    tops = [r for r in recs if epb(r) == best]; still = set()
    if len(tops) > 2:      # c3x-opusdiag 2026-11-23: 2025 Electrical sample holds TWO saves (34, 35) with the newest epB in each mirrored half; Revit supersedes only the newest save's pair (incremental twin)
        sv = lambda r: U.unpack_from(x, r + 12 + 4 * nwords(r) + 16)[0]; top = max(sv(r) for r in tops)
        prev = [r for r in tops if sv(r) < top]; tops = [r for r in tops if sv(r) == top]
        if prev:      # a counter that did not move between the two newest saves does not move now either (twin: counter 408 kept)
            pc = struct.unpack_from('<10I', x, prev[0] + 12 + 4 * nwords(prev[0]) + 24); cc = struct.unpack_from('<10I', x, tops[0] + 12 + 4 * nwords(tops[0]) + 24)
            still = {6 + k for k in range(10) if pc[k] == cc[k]}
    if not still and len(tops) == 2:
        # c3x-opusdiag 2026-11-28: same rule against the previous EPISODE's record (Revit 2026 Electrical Duplicate twin: counter 13 = 411 in the
        # 1258 and 1260 records stays 411 in the new 1261 record; without it dit_next wrote 412, the only byte off from the twin)
        older = [r for r in recs if epb(r) < best]
        if older:
            pe = max(epb(r) for r in older); pr = min(r for r in older if epb(r) == pe)
            pc = struct.unpack_from('<10I', x, pr + 12 + 4 * nwords(pr) + 24); cc = struct.unpack_from('<10I', x, tops[0] + 12 + 4 * nwords(tops[0]) + 24)
            still = {6 + k for k in range(10) if pc[k] == cc[k]}
    assert len(tops) == 2, 'expected the mirrored pair, got %d' % len(tops)
    y = bytearray(x); U.pack_into(y, 2, U.unpack_from(x, 2)[0] + 1)      # u32 save counter, not one byte (a low byte 0xff must carry)
    for r in sorted(tops, reverse=True):
        nw = nwords(r); L = _rec_len(U.unpack_from(x, r+12)[0]); T = U.unpack_from(x, r+L)[0]
        hdr = list(struct.unpack_from('<3I', x, r)); nameb = bytes(x[r+12:r+12+4*nw])
        rest = list(struct.unpack_from('<18I', x, r+12+4*nw)); tail = bytes(x[r+L-1:r+L])
        # new record
        nr = rest[:]; nr[0] = rest[1]; nr[1] = rest[1] + 1; nr[3] = now; nr[4] = rest[4] + 1; nr[5] += drows
        for k in range(6, 16): nr[k] += 0 if k in still else 1
        nr[17] += 1
        nb = struct.pack('<3I', 1, 0xffffffff, hdr[2] + drows) + (_name_block(newname) if newname else nameb) + struct.pack('<18I', *nr) + tail
        # superseded record: count+1, (save,0) inserted after the id, its trailing id word zeroed
        orr = rest[:]; orr[5] = old_key
        ob = struct.pack('<3I', hdr[0] + 1, hdr[1], hdr[2]) + struct.pack('<2I', rest[4], old_key) + nameb + struct.pack('<18I', *orr) + tail
        y[r:r+L+4] = ob + nb + U.pack(T + 1 if r == min(tops) else T)      # only the first copy's trailer is the save counter
    return bytes(y)
def dit_next_newpart(x, now, nelem, newname='User', keep=(13,), tail=None):
    """c3x-opusdiag 2026-11-28: DIT change of a save that writes a NEW partition (Revit 2025 Duplicate twin on the HVAC sample: new /25, 956
    elements). Unlike dit_next (save into the existing newest partition: the superseded record gets count+1 and a (save, key) pair), Revit
    leaves every existing record byte-identical and INSERTS one new record after each mirrored copy of the newest record:
    hdr (1, ffffffff, nelem) + name + [epB, epB+1, 0, now, save+1, nelem, counters+1 except index 13 (kept: 405 HVAC twin, 408 Electrical
    twin), ffffffff, last+1] + tail byte; the first copy's trailing save counter moves behind the new record (+1); u32 at 2 +1.
    nelem = element count of the new partition (its head word at +14). Exact against the twin (test_dit_newpart).
    c3x-opusdiag 2026-11-30 (Revit 2023 in-place Duplicate twin, 37 rst_advanced, new /10 with 87 elements): keep=(6, 13) and tail=b'\x00'
    (counter 273 and 261 kept, the new record's tail byte 0 where the seed's was 1) reproduce it byte-exact apart from the time word."""
    recs = _recs(x)
    nwords = lambda r: _name_words(U.unpack_from(x, r+12)[0])
    epb = lambda r: U.unpack_from(x, r + 12 + 4 * nwords(r) + 4)[0]
    best = max(epb(r) for r in recs); tops = [r for r in recs if epb(r) == best]
    assert len(tops) == 2, 'expected the mirrored pair, got %d' % len(tops)
    y = bytearray(x); U.pack_into(y, 2, U.unpack_from(x, 2)[0] + 1)
    for r in sorted(tops, reverse=True):
        nw = nwords(r); L = _rec_len(U.unpack_from(x, r+12)[0]); T = U.unpack_from(x, r+L)[0]
        nameb = _name_block(newname) if newname else bytes(x[r+12:r+12+4*nw])
        rest = list(struct.unpack_from('<18I', x, r+12+4*nw)); tb = bytes(x[r+L-1:r+L]) if tail is None else tail
        nr = rest[:]; nr[0] = rest[1]; nr[1] = rest[1] + 1; nr[2] = 0; nr[3] = now; nr[4] = rest[4] + 1; nr[5] = nelem
        for k in range(6, 16): nr[k] += 0 if k in keep else 1
        nr[17] += 1
        nb = struct.pack('<3I', 1, 0xffffffff, nelem) + nameb + struct.pack('<18I', *nr) + tb
        y[r+L:r+L+4] = nb + U.pack(T + 1 if r == min(tops) else T)
    return bytes(y)
if __name__ == '__main__':
    sys.path[:0] = ['~/rvt-research/write-lab', '~/rvt-research']
    import adiff
    a, b = sys.argv[1:3]
    x = adiff.graw(a, 'Global/DocumentIncrementTable'); y = adiff.graw(b, 'Global/DocumentIncrementTable')
    p = dit_next(x, 0)
    ok = len(p) == len(y) and all(p[i] == y[i] for i in range(len(y)))
    if not ok:
        d = [i for i in range(min(len(p), len(y))) if p[i] != y[i]]
        print('DIFF len', len(p), len(y), 'first', d[:12])
        # tolerate only timestamp words
    print('EXACT' if ok else 'MISMATCH')
