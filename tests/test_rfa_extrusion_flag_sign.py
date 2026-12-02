"""regression (c6x-opusfams 2026-11-26, item 34): rfa_set_extrusion_end and the Z flag byte (offset 159 of the 3060-byte Z item).
Revit 2024 pairs (Generic Model, 3x5 rectangle extrusion 2916; local files ~/scratch-c6xof/fx/fe2024_<tag>_{a,b}.rfa, skipped when absent) show the flag is extrusion STATE:
0x04 iff start + end < 0. Since 2026-12-02 (item 38f) the tool writes the byte by the Z state model, so every case must match Revit's byte:
  cross (start -0.5, end 0.2 -> 1.5): Revit 0x04 -> 0x00; accepted, our byte equals Revit's (before 11-26 the tool kept the stale 0x04; 11-26..12-02 it refused)
  neg   (start -2.0, end -1.0 -> -0.3): flag stays 0x04 in Revit; accepted, our flag byte equals Revit's
  small (start 0.4, end 1.7 -> 1.0): flag stays 0x00; accepted, our flag byte equals Revit's"""
import os, sys, struct, tempfile
H = os.path.dirname(os.path.abspath(__file__)); R = os.path.join(H, '..'); sys.path.insert(0, R); sys.path.insert(0, os.path.join(R, 'tools'))
from rvtballet import segedit as SE
import rfa_set_extrusion_end as T
FX = os.path.expanduser('~/scratch-c6xof/fx')
CASES = {'cross': ('1.5', True), 'neg': ('-0.3', True), 'small': ('1.0', True)}
if not all(os.path.exists(os.path.join(FX, 'fe2024_%s_%s.rfa' % (k, n))) for k in CASES for n in 'ab'): print('skip'); sys.exit(0)


def flag(p, eid=2916):
    s = SE.Session(p); W = s.ctx.W; t = s.template(eid); zk = t['_zk']; L = struct.unpack('<I', s.J.get(zk + W + 4, 4))[0]
    return s.J.get(zk + W + 8, L)[159]


fails = 0
with tempfile.TemporaryDirectory() as td:
    for k, (end, accept) in CASES.items():
        a, b = (os.path.join(FX, 'fe2024_%s_%s.rfa' % (k, n)) for n in 'ab'); out = os.path.join(td, k + '.rfa'); before = open(a, 'rb').read()
        rc = T.main([a, out, '2916', end])
        ok = open(a, 'rb').read() == before
        if accept: ok = ok and rc == 0 and flag(out) == flag(b)
        else: ok = ok and rc == 2 and not os.path.exists(out)
        print('PASS' if ok else 'FAIL', k, 'rc', rc); fails += not ok
print('RESULT', 'FAIL' if fails else 'PASS'); sys.exit(1 if fails else 0)
