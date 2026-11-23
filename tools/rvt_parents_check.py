#!/usr/bin/env python3
"""rvt_parents_check.py SEED OUT: offline check that every element NEW in OUT (ids not in SEED) has a header whose
deletion parents (ElementHeader.m_parents.m_deletion) are all existing element ids of OUT (or the element itself).

Why (c3x-opusjudge 2026-11-23, Site 2026): our ADD writer copied a template wall's header into the new wall; its
deletion-parent list held id 0 (the template's slot for the created phase, while the new record says phase 118390).
Revit 2026 opened the file and silently dropped the wall (a child whose deletion parent is missing is deleted on load).
The same output with Revit's header kept the wall (VM PASS). Revit's own list = {level, created phase, type,
ElementId parameter values, self}, sorted.

c3x-opusjudge 2026-11-23: srs_dphase (deletion list = Revit's, regenOnly [30] and appearance [30, 441466, 30] ours)
was also dropped, so all three lists are checked: every id must exist, and each list must be strictly ascending
(Revit writes them sorted, without duplicates; RVT_PARENTS_ORDER=0 disables the order rule).

exit 0 = all new elements pass, 1 = a dangling deletion parent, 2 = could not check. Reads with the research reader
(~/rvt-research/write-lab); Autodesk samples / synthetic only in tracked tests."""
import os, re, sys

sys.path.insert(0, os.path.expanduser('~/rvt-research/write-lab'))


LISTS = ('m_deletion', 'm_regenOnly', 'm_appearanceParents')
WHAT = {'m_deletion': 'deletion', 'm_regenOnly': 'regenOnly', 'm_appearanceParents': 'appearance'}


def eids(v, w=8):
    # ids are signed (w bytes: 4 in 2020-2023, 8 in 2024+): built-in ids (-1, -12, -7109, ...) may print as 2**(8w) - n;
    # Revit sorts the lists signed
    b = 8 * w
    return [(i - (1 << b) if (1 << (b - 1)) <= i < (1 << b) else i) for i in (int(x) for x in re.findall(r'EID\((-?\d+)\)', str(v)))]


def check(seed, out):
    import rvtgen, wledit
    base = set(wledit.Editor(seed).m.ids)
    g = rvtgen.Gen(out)
    ids = set(g.e.m.ids)
    bad = []; gens = {}
    new = sorted(ids - base)
    for t in new:
        try:
            T = g.template(t)
        except Exception as ex:
            m = re.search(r"record in \['([^']+)'\]", str(ex))      # multi-partition file: the record lives in another partition (2025 Structural col add)
            try:
                if not m: raise ex
                if m.group(1) not in gens: gens[m.group(1)] = rvtgen.Gen(out, part=m.group(1))
                T = gens[m.group(1)].template(t)
            except Exception as ex2:      # no decodable header: cannot vouch for it
                bad.append((t, 'header not decodable: %s' % str(ex2)[:80])); continue
        for fld in LISTS:
            dl = [v for n, o, e, v in T['hlog'] if n == 'ElementParents.' + fld]
            if not dl:
                continue
            x = eids(dl[0], getattr(g, 'W', 8))
            for p in x:
                if p >= 0 and p != t and p not in ids:      # negative = built-in id, never an element of the file
                    bad.append((t, '%s parent %d does not exist' % (WHAT[fld], p)))
            if os.environ.get('RVT_PARENTS_ORDER') != '0' and any(b <= a for a, b in zip(x, x[1:])):
                bad.append((t, '%s list %s is not strictly ascending (duplicate or unsorted)' % (WHAT[fld], x[:8])))
    return new, bad



def gate(seed, out):
    """writer gate: remove OUT and exit with REFUSED when a new element's header parents fail (or cannot be checked).
    RVT_ADD_PARENTS_FORCE=1 keeps the output for experiments."""
    try:
        new, bad = check(seed, out)
    except Exception as ex:
        bad = [(0, 'parents check could not run: %s' % str(ex)[:120])]
    if bad and os.environ.get('RVT_ADD_PARENTS_FORCE') != '1':
        if os.path.exists(out): os.remove(out)
        sys.exit('REFUSED: new element header parents invalid (%s); Revit would drop or reject the element; output removed'
                 % '; '.join('%d: %s' % b for b in bad[:3]))
    return bad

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
