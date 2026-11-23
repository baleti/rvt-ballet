#!/usr/bin/env python3
"""rvt_elem_header.py: parse one ElementHeader record of a Revit 2024+ partition (8-byte ids), as found at the
start of a partition's joined (decompressed) bytes.

Layout decoded 2026-11-23 (c3x-opusjudge, Site 2026 Revit-made twin vs our ADD output):
  u64 element id | u32 length L | u16 tag (0x05e5 seen) | u32 count N |
  N x 22-byte parameter last-set entries: i64 BuiltInParameter id (negative), i64 -1, u16 4, u32 save episode |
  remainder (bounds block and an element-reference list; not decoded here).
The parameter entries are sorted ascending by id. They name the parameters last set on the element and the
save episode that set them. Revit derives this header from the element; a writer that copies a template element's
header into a new element makes Revit 2026 drop the new element silently (proven: Site 2026, header transplant PASS).

usage: rvt_elem_header.py FILE PARTITION [OFFSET]   (reads FILE with the research reader; prints the parsed header)"""
import struct

ENTRY = 22
_MID = b'\xff' * 8 + b'\x04\x00'


def parse(buf, off=0):
    """Parse the header at buf[off:]. Returns dict(id, length, tag, entries=[(param_id, episode)], end) or raises ValueError."""
    if len(buf) < off + 18:
        raise ValueError('header truncated')
    eid, L, tag, n = struct.unpack_from('<QIHI', buf, off)
    p = off + 18
    if n > 4096 or len(buf) < p + n * ENTRY:
        raise ValueError('implausible parameter count %d' % n)
    ents = []
    for k in range(n):
        q = p + k * ENTRY
        pid, = struct.unpack_from('<q', buf, q)
        if buf[q + 8:q + 18] != _MID:
            raise ValueError('entry %d: unexpected filler %s' % (k, buf[q + 8:q + 18].hex()))
        ep, = struct.unpack_from('<I', buf, q + 18)
        ents.append((pid, ep))
    return dict(id=eid, length=L, tag=tag, entries=ents, end=p + n * ENTRY)


def build_entries(entries):
    """Inverse of the entry part of parse(): bytes for a sorted list of (param_id, episode)."""
    out = b''
    for pid, ep in sorted(entries):
        out += struct.pack('<q', pid) + _MID + struct.pack('<I', ep)
    return out


def diff(a, b):
    """Parameter-log difference between two parsed headers: (only in a, only in b, same id different episode)."""
    da = dict(a['entries']); db = dict(b['entries'])
    return (sorted(set(da) - set(db)), sorted(set(db) - set(da)),
            sorted(k for k in set(da) & set(db) if da[k] != db[k]))


if __name__ == '__main__':
    import os, sys
    sys.path.insert(0, os.path.expanduser('~/rvt-research/write-lab'))
    import wlrec
    f, pn = sys.argv[1], sys.argv[2]; off = int(sys.argv[3]) if len(sys.argv) > 3 else 0
    J = bytes(wlrec.Model(f).parts[pn]['joined'][off:off + 65536])
    h = parse(J)
    print('id', h['id'], 'L', h['length'], 'tag 0x%04x' % h['tag'], 'entries', len(h['entries']))
    for pid, ep in h['entries']:
        print('  ', pid, ep)
