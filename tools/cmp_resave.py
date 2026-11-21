#!/usr/bin/env python3
"""cmp_resave.py rfacheck.tsv : compare first-open vs after Revit SaveAs+reopen (RFA_RESAVE=1 runs).
TVAL vs RTVAL (numeric tol 1e-9) and CNT vs RCNT (element counts per class). Prints counts; exit 1 on any difference."""
import sys
def load(path, a, b):
    A, B = {}, {}
    for l in open(path, encoding='utf-8', errors='replace'):
        p = l.rstrip('\r\n').split('\t')
        if p[0] == a and len(p) >= 4: A.setdefault(tuple(p[1:-1]), []).append(p[-1])
        elif p[0] == b and len(p) >= 4: B.setdefault(tuple(p[1:-1]), []).append(p[-1])
    return A, B  # lists: a family can hold two parameters with the same name
def same(v, w):
    try: return abs(float(v) - float(w)) <= 1e-9
    except ValueError: return v == w
bad = 0
for a, b in (('TVAL', 'RTVAL'), ('CNT', 'RCNT')):
    A, B = load(sys.argv[1], a, b)
    if not B: print(a, len(A), b, 0, '(no resave data)'); continue
    def eq(v, w): return len(v) == len(w) and all(same(x, y) for x, y in zip(sorted(v), sorted(w)))
    d = sum(1 for k, v in A.items() if k not in B or not eq(v, B[k])) + len(set(B) - set(A))
    print(a, sum(map(len, A.values())), b, sum(map(len, B.values())), 'differences', d); bad += d
# FORM vs RFORM: element ids may change on save, so compare the sorted multiset of (file, class, solid, volume, nsolids, bbox)
def forms(tag):
    out = {}
    for l in open(sys.argv[1], encoding='utf-8', errors='replace'):
        p = l.rstrip('\r\n').split('\t')
        if p[0] == tag and len(p) >= 8: out.setdefault(p[1], []).append(tuple(p[2:3] + p[4:]))
    return out
F, RF = forms('FORM'), forms('RFORM')
if RF:
    d = sum(1 for k in set(F) | set(RF) if sorted(F.get(k, [])) != sorted(RF.get(k, [])))
    print('FORM files', len(F), 'RFORM files', len(RF), 'files with differing geometry', d); bad += d
else: print('FORM', sum(map(len, F.values())), 'RFORM 0 (no resave data)')
sys.exit(1 if bad else 0)
