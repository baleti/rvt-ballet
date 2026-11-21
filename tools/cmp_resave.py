#!/usr/bin/env python3
"""cmp_resave.py rfacheck.tsv : compare first-open vs after Revit SaveAs+reopen (RFA_RESAVE=1 runs).
TVAL vs RTVAL (numeric tol 1e-9) and CNT vs RCNT (element counts per class). Prints counts; exit 1 on any difference."""
import sys
def load(path, a, b):
    A, B = {}, {}
    for l in open(path, encoding='utf-8', errors='replace'):
        p = l.rstrip('\r\n').split('\t')
        if p[0] == a and len(p) >= 4: A[tuple(p[1:-1])] = p[-1]
        elif p[0] == b and len(p) >= 4: B[tuple(p[1:-1])] = p[-1]
    return A, B
def same(v, w):
    try: return abs(float(v) - float(w)) <= 1e-9
    except ValueError: return v == w
bad = 0
for a, b in (('TVAL', 'RTVAL'), ('CNT', 'RCNT')):
    A, B = load(sys.argv[1], a, b)
    if not B: print(a, len(A), b, 0, '(no resave data)'); continue
    d = sum(1 for k, v in A.items() if k not in B or not same(v, B[k])) + len(set(B) - set(A))
    print(a, len(A), b, len(B), 'differences', d); bad += d
sys.exit(1 if bad else 0)
