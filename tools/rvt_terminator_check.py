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
sys.path.insert(0, os.path.expanduser('~/rvt-research/write-lab'))


def id_width(S):
    import rvtw
    P = rvtw.Stream(S['Global/ElemTable'].data).payload; i = P.find(rvtw.GZ)
    et = zlib.decompressobj(-15).decompress(P[i + 10:]); n = struct.unpack_from('<I', et, 2)[0]
    return 8 if 0 <= len(et) - 6 - 40 * n < 32 else 4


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


def stream_violations(data, W):
    """violations of one Partitions/N stream given its raw CFB stream bytes"""
    import rvtw, wlpart
    pt = wlpart.Partition(rvtw.Stream(data), 12 + W)
    if pt.n < 2: return []
    return violations_of_partition([m['raw'] for m in pt.mem], [len(g) for g in pt.gaps], W)[0]


def check(f):
    import cfb, rvtw, wlpart
    S = cfb.CFB(open(f, 'rb').read()).streams(); W = id_width(S); res = []; tot = 0
    for n, e in sorted(S.items()):
        if not n.startswith('Partitions/'): continue
        pt = wlpart.Partition(rvtw.Stream(e.data), 12 + W)
        if pt.n < 2: continue
        v, nt = violations_of_partition([m['raw'] for m in pt.mem], [len(g) for g in pt.gaps], W)
        tot += nt; res += [(n,) + x for x in v]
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
