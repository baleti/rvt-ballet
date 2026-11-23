#!/usr/bin/env python3
"""rvt_survivor_parents.py BASE OUT: offline check of a DELETE output: no surviving element of OUT may name a deleted
element (id in BASE, not in OUT) in its header parent lists (ElementParents m_deletion / m_regenOnly / m_appearanceParents).

Why (c3x-opusjudge 2026-11-23): Revit deletes a child whose header parent is missing when it loads the file. A delete
that leaves such a survivor is a silent cascade: the file opens clean, but more elements vanish than the user deleted
(judge verdict 'N undeclared missing'). tools/rvt_dangling_out.py covers references in record fields, not headers.
Method: raw search of each deleted id in the header region of every partition (fast), then a decode of the owning
headers (as rvtedit.Edit.dependents does) to confirm the id is in a parent list.

exit 0 = no survivor names a deleted id, 1 = survivors found (listed), 2 = could not check."""
import bisect, os, struct, sys

sys.path.insert(0, os.path.expanduser('~/rvt-research/write-lab'))
LISTS = ('ElementParents.m_deletion', 'ElementParents.m_regenOnly', 'ElementParents.m_appearanceParents')


def header_hits(g, deleted, alive):
    """(survivor id, list name, deleted id) for partition Gen g"""
    W = g.W; bj = g.bj; EHT = g.EHT; starts = []; q = 0
    while bj[q + W + 4:q + W + 6] == EHT:
        starts.append(q); q += W + 4 + struct.unpack_from('<I', bj, q + W)[0] + 4
    hend = q; owners = {}
    for d in deleted:
        idb = d.to_bytes(W, 'little'); k = -1
        while True:
            k = bj.find(idb, k + 1)
            if k < 0 or k >= hend: break
            i = bisect.bisect_right(starts, k) - 1
            if i >= 0: owners.setdefault(starts[i], set()).add(d)
    out = []
    for hk, ds in sorted(owners.items()):
        oid = int.from_bytes(bj[hk:hk + W], 'little')
        if oid not in alive: continue
        g.e.m.dec.log = []; g.e.m.dec.trace = True; g.e.m.dec.record(bj, hk - 4, True)
        for l in g.e.m.dec.log:
            if l[1] in LISTS:
                ids = list_ids(bj, l[2], l[3], W)
                for d in ds:
                    if d in ids: out.append((oid, l[1].split('.')[-1], d))
    return out


def list_ids(bj, o, e, W):
    """ids of a header id list field at bj[o:e] (u32 count + W-byte ids). Parsed from the bytes: the decoder's logged value is cut at 60 characters
    (rvt_decode.py), so 'EID(n)' in str(value) misses ids past the 5th or 6th entry (false PASS on long lists, e.g. view 4664 of the 2026 template)."""
    c = struct.unpack_from('<I', bj, o)[0] if e - o >= 4 else -1
    if e - o != 4 + c * W: raise ValueError('id list at %d: %d bytes, count %d, id width %d' % (o, e - o, c, W))
    return {int.from_bytes(bj[o + 4 + j * W:o + 4 + (j + 1) * W], 'little') for j in range(c)}


def check(base, out):
    import rvtgen, wledit
    alive = set(wledit.Editor(out).m.ids)
    deleted = sorted(set(wledit.Editor(base).m.ids) - alive)
    hits = []
    if not deleted: return deleted, hits
    g0 = rvtgen.Gen(out)
    for pn in sorted(n for n in g0.e.m.parts if n.startswith('Partitions/')):
        g = g0 if pn == g0.pn else rvtgen.Gen(out, part=pn)
        hits += header_hits(g, deleted, alive)
    return deleted, sorted(set(hits))


if __name__ == '__main__':
    try:
        deleted, hits = check(sys.argv[1], sys.argv[2])
    except Exception as ex:
        print('CANNOT CHECK: %s' % str(ex)[:200]); sys.exit(2)
    print('deleted', len(deleted))
    for oid, lst, d in hits:
        print('FAIL survivor %d names deleted %d in %s (Revit deletes it on load)' % (oid, d, lst))
    print('RESULT', 'FAIL' if hits else 'PASS', 'survivors', len({h[0] for h in hits}))
    sys.exit(1 if hits else 0)
