#!/usr/bin/env python3
"""rvt_parents_check.py SEED OUT: offline check that every element NEW in OUT (ids not in SEED) has a header whose
deletion parents (ElementHeader.m_parents.m_deletion) are all existing element ids of OUT (or the element itself).

Why (c3x-opusjudge 2026-11-23, Site 2026): our ADD writer copied a template wall's header into the new wall; its
deletion-parent list held id 0 (the template's slot for the created phase, while the new record says phase 118390).
Revit 2026 opened the file and silently dropped the wall (a child whose deletion parent is missing is deleted on load).
The same output with Revit's header kept the wall (VM PASS). Revit's own list = {level, created phase, type,
ElementId parameter values, self}, sorted.

exit 0 = all new elements pass, 1 = a dangling deletion parent, 2 = could not check. Reads with the research reader
(~/rvt-research/write-lab); Autodesk samples / synthetic only in tracked tests."""
import os, re, sys

sys.path.insert(0, os.path.expanduser('~/rvt-research/write-lab'))


def eids(v):
    return [int(x) for x in re.findall(r'EID\((-?\d+)\)', str(v))]


def check(seed, out):
    import rvtgen, wledit
    base = set(wledit.Editor(seed).m.ids)
    g = rvtgen.Gen(out)
    ids = set(g.e.m.ids)
    bad = []
    new = sorted(ids - base)
    for t in new:
        try:
            T = g.template(t)
        except Exception as ex:          # no decodable header: cannot vouch for it
            bad.append((t, 'header not decodable: %s' % str(ex)[:80])); continue
        dl = [v for n, o, e, v in T['hlog'] if n == 'ElementParents.m_deletion']
        if not dl:
            continue
        for p in eids(dl[0]):
            if p != t and p not in ids:
                bad.append((t, 'deletion parent %d does not exist' % p))
    return new, bad


if __name__ == '__main__':
    try:
        new, bad = check(sys.argv[1], sys.argv[2])
    except Exception as ex:
        print('CANNOT CHECK: %s' % str(ex)[:200]); sys.exit(2)
    print('new elements', len(new))
    for t, why in bad:
        print('FAIL', t, why)
    print('RESULT', 'FAIL' if bad else 'PASS')
    sys.exit(1 if bad else 0)
