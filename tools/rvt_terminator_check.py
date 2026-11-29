#!/usr/bin/env python3
"""rvt_terminator_check.py FILE...: member-boundary rule for Revit Partitions streams (c7x-opusyears 2026-11-23). Read-only.

RULE (measured on Revit-written files, see docs in PATTERNS 'WRITER: terminator ends its member'):
every chain terminator record (record id = all ones, empty body) is the LAST record of its gzip member,
i.e. Revit flushes the member right after a terminator. A writer that re-cuts members (record grew past
the 131072-byte member limit) must keep that: a re-cut that leaves a terminator in the middle of a member
made Revit 2021 refuse the file (CorruptModelException, j51 2021_long4000_RAW) although every 32-byte
frame field was rule-consistent (rvt_frames_regen 286/286).

Exit 0 when every terminator ends its member, 1 when any does not, 2 when a file cannot be read.
Prints one line per file (and per violation)."""
import sys, os, struct, bisect, zlib
SPLIT = os.environ.get('RVT_TERM_SPLIT') == '1'      # also check rule (d) in check()/CLI
CUT = os.environ.get('RVT_TERM_CUT') == '1'      # also check rule (c) in check()/CLI
EARLY = os.environ.get('RVT_TERM_EARLY') == '1'      # also check rule (a) in check()/CLI
LIMIT = 131072
# rule (c), c4x-opusyears 2026-11-23: a member that ends MID-RECORD is full: its raw length is one of these (68 Autodesk samples 2017-2026,
# 2384 mid-record member ends: 4-byte ids 131072 x538, 131080 x113, 131084 x805; 8-byte ids 131072 x495, 131088 x433; no other size)
FULL = {4: (131072, 131080, 131084), 8: (131072, 131088)}
sys.path.insert(0, os.path.expanduser('~/rvt-research/write-lab'))


def id_width(S):
    import rvtw
    P = rvtw.Stream(S['Global/ElemTable'].data).payload; i = P.find(rvtw.GZ)
    et = zlib.decompressobj(-15).decompress(P[i + 10:]); n = struct.unpack_from('<I', et, 2)[0]
    return rvtw.elemtable_id_width(et)      # 2024+ families carry a 600-byte ElemTable trailer (c3x-opusjudge 262)


def violations_of_partition(raws, gaplens, W):
    """[(member index, terminator offset, bytes after it in the member)] for a partition given its member payloads"""
    import framegen
    offs = [0]
    for r in raws: offs.append(offs[-1] + len(r))
    ones = (1 << (8 * W)) - 1; out = []; nterm = 0
    for a, b in framegen.sections(gaplens, len(raws)):
        recs, bj = framegen.walk_section2(raws, offs, a, b, W); base = offs[a]
        for q, h in recs:
            if q + 4 + W - base > len(bj) or int.from_bytes(bj[q + 4 - base:q + 4 - base + W], 'little') != ones: continue
            if q + h - base > len(bj): continue
            body = struct.unpack_from('<I', bj, q - base + h - 4)[0]
            if body: continue
            nterm += 1
            end = q + 4 + h            # offset just after the terminator header (walk offsets q are 4 bytes before the header start)
            k = bisect.bisect_right(offs, q + 4) - 1
            if k >= len(raws): continue
            if offs[k + 1] != end: out.append((k, q + 4, offs[k + 1] - end))
    return out, nterm


def split_violations_of_partition(raws, gaplens, W):
    """rule (d), c7x-opusyears 2026-11-23: a record that spans member boundaries (split mid-record, larger than the space left) ENDS its member:
    42/42 split records on 4 samples 2020-2026. Returns [(member index of the last piece, record start, bytes after the record in that member)]"""
    import framegen
    offs = [0]
    for r in raws: offs.append(offs[-1] + len(r))
    out = []
    for a, b in framegen.sections(gaplens, len(raws)):
        recs, bj = framegen.walk_section2(raws, offs, a, b, W); st = [q + 4 for q, h in recs]
        for j in range(len(st) - 1):
            s0, s1 = st[j], st[j + 1]
            k0 = bisect.bisect_right(offs, s0) - 1; k1 = bisect.bisect_left(offs, s1) - 1
            if k1 > k0 and s1 not in offs: out.append((k1, s0, offs[k1 + 1] - s1))
    return out


def cut_violations_of_partition(raws, gaplens, W):
    """rule (c): [(member index, record start, member raw length)] for every member that ends inside a record while its length is not a FULL size"""
    import framegen
    offs = [0]
    for r in raws: offs.append(offs[-1] + len(r))
    out = []; full = FULL.get(W, ())
    for a, b in framegen.sections(gaplens, len(raws)):
        recs, bj = framegen.walk_section2(raws, offs, a, b, W); st = [q + 4 for q, h in recs]
        for j in range(len(st) - 1):
            s0, s1 = st[j], st[j + 1]
            k0 = bisect.bisect_right(offs, s0) - 1
            for k in range(k0, len(raws)):
                if offs[k + 1] >= s1: break
                if len(raws[k]) not in full: out.append((k, s0, len(raws[k])))
    return out


def stream_cut_violations(data, W):
    import rvtw, wlpart
    pt = wlpart.Partition(rvtw.Stream(data), 12 + W)
    if pt.n < 2: return []
    return cut_violations_of_partition([m['raw'] for m in pt.mem], [len(g) for g in pt.gaps], W)


def early_violations_of_partition(raws, gaplens, W):
    """rule (a), c4x-opusyears 2026-11-24 (logic of the c7x-opusyears cut-rule derivation): a member that ends exactly at a record boundary ends there because
    (1) the record before is a chain terminator, (2) the record before started in an earlier member (end of a split record), (3) it is the last member of its
    section, or (4) the following record would not fit (its end would pass LIMIT bytes from the member start). Anything else is an EARLY end:
    [(member index, member raw length, bytes up to the end of the next record)]. Revit files: 0 early ends (68 samples 2017-2026).
    DIAGNOSTIC ONLY, never a gate rule: Revit ACCEPTS early ends (VM-PASS delete outputs carry 2-4 each, shrunk members; c4x-opusyears 2026-11-24)."""
    import framegen
    offs = [0]
    for r in raws: offs.append(offs[-1] + len(r))
    ones = (1 << (8 * W)) - 1; out = []
    for a, b in framegen.sections(gaplens, len(raws)):
        recs, bj = framegen.walk_section2(raws, offs, a, b, W); base = offs[a]
        starts = sorted(q + 4 for q, h in recs)
        tends = set(q + 4 + h for q, h in recs if q + 4 + W - base <= len(bj) and int.from_bytes(bj[q + 4 - base:q + 4 + W - base], 'little') == ones)
        for k in range(a, b - 1):
            end = offs[k + 1]
            if end in tends: continue
            ii = bisect.bisect_left(starts, end)
            if not (ii < len(starts) and starts[ii] == end): continue      # mid-record end: rule (c)
            if ii > 0 and bisect.bisect_right(offs, starts[ii - 1]) - 1 < k: continue
            i = bisect.bisect_right(starts, end); nxt = starts[i] if i < len(starts) else None
            if nxt is not None and nxt - offs[k] > LIMIT: continue
            out.append((k, end - offs[k], (nxt - offs[k]) if nxt is not None else -1))
    return out


def stream_early_violations(data, W):
    import rvtw, wlpart
    pt = wlpart.Partition(rvtw.Stream(data), 12 + W)
    if pt.n < 2: return []
    return early_violations_of_partition([m['raw'] for m in pt.mem], [len(g) for g in pt.gaps], W)


def stream_violations(data, W):
    """violations of one Partitions/N stream given its raw CFB stream bytes"""
    import rvtw, wlpart
    pt = wlpart.Partition(rvtw.Stream(data), 12 + W)
    if pt.n < 2: return []
    return violations_of_partition([m['raw'] for m in pt.mem], [len(g) for g in pt.gaps], W)[0]


def stream_split_violations(data, W):
    import rvtw, wlpart
    pt = wlpart.Partition(rvtw.Stream(data), 12 + W)
    if pt.n < 2: return []
    return split_violations_of_partition([m['raw'] for m in pt.mem], [len(g) for g in pt.gaps], W)


def check(f):
    import cfb, rvtw, wlpart
    S = cfb.CFB(open(f, 'rb').read()).streams(); W = id_width(S); res = []; tot = 0
    for n, e in sorted(S.items()):
        if not n.startswith('Partitions/'): continue
        pt = wlpart.Partition(rvtw.Stream(e.data), 12 + W)
        if pt.n < 2: continue
        v, nt = violations_of_partition([m['raw'] for m in pt.mem], [len(g) for g in pt.gaps], W)
        tot += nt; res += [(n,) + x for x in v]
        if SPLIT: res += [(n,) + x for x in split_violations_of_partition([m['raw'] for m in pt.mem], [len(g) for g in pt.gaps], W)]
        if CUT: res += [(n,) + x for x in cut_violations_of_partition([m['raw'] for m in pt.mem], [len(g) for g in pt.gaps], W)]
        if EARLY: res += [(n,) + x for x in early_violations_of_partition([m['raw'] for m in pt.mem], [len(g) for g in pt.gaps], W)]
    return res, tot


def main(argv):
    rc = 0
    for f in argv:
        try: v, nt = check(f)
        except Exception as ex:
            print('ERROR %s %s: %s' % (f, type(ex).__name__, ex)); rc = max(rc, 2); continue
        print('%s %s terminators %d violations %d' % ('BAD' if v else 'OK', f, nt, len(v)))
        for x in v[:20]: print('  %s member %d terminator at %d, %d bytes follow it in the member' % x)
        if v: rc = max(rc, 1)
    return rc


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
