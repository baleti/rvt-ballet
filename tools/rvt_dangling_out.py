"""Offline check of a saved output against its base (c1x-opusmoves 2026-11-23): records of OUT that name an element id (EID(n) in their decoded fields)
which no longer exists in OUT, and did not already dangle in BASE. A delete that leaves such references is semantically wrong even when Revit
opens the file (the level delete override that removed level 5855 alone left 6 survivors naming it).
usage: rvt_dangling_out.py BASE OUT   -> prints NEW dangling (record, class, missing id) lines, exit 1 when any, 0 when none"""
import os, re, sys
sys.path[:0] = [os.path.expanduser('~/rvt-research')]
import rvt_xcache
P = re.compile(r'EID\((\d+)\)')


def dangling(path):
    R = {int(k[0]): (str(k[1]), str(r.get('fields'))) for k, r in rvt_xcache.get_x(path)['recs'].items()}
    return {(i, c, int(x)) for i, (c, s) in R.items() for x in P.findall(s) if int(x) < 2 ** 40 and not 0xFFFFFF00 <= int(x) <= 0xFFFFFFFF and int(x) not in R}      # 4-byte ids (2020-2023) are read unsigned: -1..-256 (InvalidElementId, designOption -4) are not element ids (c7x-opusmoves: 14 false hits on a 2023 level delete)


def new_dangling(base, out):
    b = {(i, x) for i, c, x in dangling(base)}
    return sorted(t for t in dangling(out) if (t[0], t[2]) not in b)


if __name__ == '__main__':
    r = new_dangling(sys.argv[1], sys.argv[2])
    for i, c, x in r[:50]: print('DANGLING record %d (%s) names missing %d' % (i, c, x))
    print('new dangling references: %d' % len(r)); sys.exit(1 if r else 0)
