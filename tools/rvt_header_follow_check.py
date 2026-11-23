#!/usr/bin/env python3
"""rvt_header_follow_check.py BASE OUT: offline check of an EDIT output: header parent lists must follow record references.

For every element present in both files whose record bytes changed: an id that the BASE header listed as a parent
(ElementParents m_deletion / m_regenOnly / m_appearanceParents) AND that the BASE record referenced, but that the OUT record
no longer references, must not stay in the OUT header (stale parent). Revit does this itself (pair c1xeid, HVAC 2024: an
ElementId type parameter 579117 -> 579118 also swaps the id in the header m_deletion); our change_type / set_type_eid kept
the old id until rvt-ballet 2eb01ec (c3x-opusjudge 2026-11-23). A stale deletion parent means deleting the old referenced
element (e.g. purging an unused type) also deletes this element.
Only partitions present in both files are compared; record references are the EID(n) values of the decoded record fields (rvt_xcache).
exit 0 = PASS, 1 = stale parents found, 2 = could not check."""
import os, re, sys

sys.path.insert(0, os.path.expanduser('~/rvt-research/write-lab'))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
LISTS = ('ElementParents.m_deletion', 'ElementParents.m_regenOnly', 'ElementParents.m_appearanceParents')


def _recs(path):
    sys.path.insert(0, os.path.expanduser('~/rvt-research'))
    import rvt_xcache
    return {int(k[0]): str(r.get('fields')) for k, r in rvt_xcache.get_x(path)['recs'].items() if k[0]}


EID = re.compile(r'EID\((\d+)\)')


def check(base, out):
    import rvtgen, rvt_parents_check as P
    fb = _recs(base); fo = _recs(out)
    changed = sorted(e for e in set(fb) & set(fo) if fb[e] != fo[e])
    if not changed: return 0, []
    gb = rvtgen.Gen(base); go = rvtgen.Gen(out); cache = {}

    def tmpl(path, g0, e):
        try: return g0.template(e), g0
        except Exception as ex:
            m = re.search(r"record in \['([^']+)'\]", str(ex))
            if not m: raise
            k = (path, m.group(1))
            if k not in cache: cache[k] = rvtgen.Gen(path, part=m.group(1))
            return cache[k].template(e), cache[k]

    def lists(T, g):
        out_ = {}
        for n, o, en, v in T['hlog']:
            if n in LISTS:
                x = P.list_bytes(T['hdr'], o, en, g.W)
                out_[n.split('.')[1]] = set(x if x is not None else P.eids(v, g.W))
        return out_
    bad = []
    for e in changed:
        gone = ({int(x) for x in EID.findall(fb[e])} - {int(x) for x in EID.findall(fo[e])}) - {e}
        if not gone: continue
        try:
            Tb, g1 = tmpl(base, gb, e); To, g2 = tmpl(out, go, e)
        except Exception as ex:
            bad.append((e, 'UNDECODABLE header: %s' % str(ex)[:60])); continue      # reader limit, not a rule hit (2023 CAD twin c2xcad23b element 4)
        Hb = lists(Tb, g1); Ho = lists(To, g2)
        for nm, hb in Hb.items():
            for x in sorted((hb & gone) & Ho.get(nm, set())):
                bad.append((e, '%s still names %d, which the record no longer references' % (nm, x)))
    return len(changed), bad


if __name__ == '__main__':
    try:
        changed, bad = check(sys.argv[1], sys.argv[2])
    except Exception as ex:
        print('CANNOT CHECK: %s' % str(ex)[:200]); sys.exit(2)
    print('changed records', changed)
    hits = [b for b in bad if not b[1].startswith('UNDECODABLE')]; und = [b for b in bad if b[1].startswith('UNDECODABLE')]
    for e, why in hits: print('FAIL', e, why)
    for e, why in und: print('CANNOT', e, why)
    print('RESULT', 'FAIL' if hits else ('CANNOT' if und else 'PASS'))
    sys.exit(1 if hits else (2 if und else 0))
