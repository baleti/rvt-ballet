"""Offline check: a placement change that leaves its dependents behind (c3x-opusmoves 2026-11-22).
usage: rvt_stale_dependents.py BASE OUT   -> prints STALE lines, exit 1 when any, 0 when none

A record X whose placement fields changed between BASE and OUT, while a record that depends on X kept its bytes, is a
semantically wrong file that still opens clean (the Revit VM judge compares files as Revit reads them, so it cannot see
dependents Revit WOULD have moved). Dependents = records naming EID(X) in a hosting or constraint field:
  m_hostId / m_embeddedTo (hosted doors/windows: Facades 2024 wall 802674 moved, its windows 802675.. not),
  m_assocLevelId / m_upToLevelId when X is a Level (twin elvl26: Revit rewrites 177 records),
  m_geomRef when X is a Grid (twin grid_mv: 6 columns move with the grid; GCSTracker and dimensions keep their bytes).
"""
import os, re, sys
sys.path[:0] = [os.path.expanduser('~/rvt-research')]
import rvt_xcache

PLACE = re.compile(r"'(?:m_origin|m_or|m_instOrigin|m_offset|m_orig)'")
HOSTF = re.compile(r"'m_(?:hostId|embeddedTo)': EID\((\d+)\)")
LEVF = re.compile(r"'m_(?:assocLevelId|upToLevelId)': EID\((\d+)\)")
GEOMREF = re.compile(r"'m_geomRef': \{[^{}]*?'m_elemId': EID\((\d+)\)")


def _recs(p):
    return {int(k[0]): (str(k[1]), str(r.get('fields'))) for k, r in rvt_xcache.get_x(p)['recs'].items()}


def _placed(s):
    """the placement-bearing substrings of a record's field dump (whole record when it carries any placement key)"""
    return s if PLACE.search(s) else ''


def stale(base, out):
    A, B = _recs(base), _recs(out)
    moved = {e for e, (c, s) in A.items() if e in B and _placed(s) and s != B[e][1]}
    res = []
    for d, (c, s) in A.items():
        if d not in B or s != B[d][1] or d in moved: continue      # removed, or changed itself
        if c == 'GCSTracker' or 'Dim' in c: continue
        refs = {int(x) for x in HOSTF.findall(s)}
        refs |= {int(x) for x in LEVF.findall(s) if A.get(int(x), ('',))[0] == 'Level'}
        refs |= {int(x) for x in GEOMREF.findall(s) if A.get(int(x), ('',))[0] == 'Grid'}
        for x in sorted(refs & moved):
            if x != d: res.append((x, A[x][0], d, c))
    return res


if __name__ == '__main__':
    r = stale(sys.argv[1], sys.argv[2])
    for x, xc, d, c in r: print('STALE moved %s %d, dependent %s %d unchanged' % (xc, x, c, d))
    print('stale dependents: %d' % len(r)); sys.exit(1 if r else 0)
