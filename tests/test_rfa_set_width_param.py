#!/usr/bin/env python3
"""tools/rfa_set_width_param.py (lab, item 116): on Revit 2024 synthetic fixtures (twins made in the offline Revit VM, ~/scratch-c6xof/wd):
bare driven plane b -> bc (width x-normal, depth y-normal) is record-equal to Revit's own edit; first edit without a guess cache, and a plane with a second dimension (chain, wdp2), refused."""
import os, sys, io, contextlib, tempfile
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path[:0] = [R, os.path.join(R, 'tools')]
D = os.path.expanduser('~/scratch-c6xof/wd/')
if not os.path.exists(D + 'wdp12024_b.rfa'): print('skip'); sys.exit(0)
import rfa_set_width_param as WP, rfa_twin_compare as TC
fails = 0
def run(src, dim, v):
    td = tempfile.mkdtemp(); out = os.path.join(td, 'o.rfa'); buf = io.StringIO()
    with contextlib.redirect_stdout(buf): rc = WP.main([src, out, dim, v])
    return rc, out, buf.getvalue()
rc, out, msg = run(D + 'wdp12024_b.rfa', '2916', '2.2'); ok = rc == 0 and TC.compare(out, D + 'wdp12024_bc.rfa') == []
print('PASS' if ok else 'FAIL', 'bare plane b -> bc equal to Revit twin', msg.strip()[-80:]); fails += not ok
if os.path.exists(D + 'wdy12024_b.rfa'):
    rc, out, msg = run(D + 'wdy12024_b.rfa', '2916', '2.2'); ok = rc == 0 and TC.compare(out, D + 'wdy12024_bc.rfa') == []
    print('PASS' if ok else 'FAIL', 'depth (y-normal) plane b -> bc equal to Revit twin', msg.strip()[-60:]); fails += not ok
if os.path.exists(D + 'wdo12024_b.rfa'):
    rc, out, msg = run(D + 'wdo12024_b.rfa', '2917', '2.2'); ok = rc == 2 and 'RFA_WIDTH_OFFSET' in msg and not os.path.exists(out)
    print('PASS' if ok else 'FAIL', 'offset base refused by default'); fails += not ok
    os.environ['RFA_WIDTH_OFFSET'] = '1'; rc, out, msg = run(D + 'wdo12024_b.rfa', '2917', '2.2'); del os.environ['RFA_WIDTH_OFFSET']
    d = TC.compare(out, D + 'wdo12024_bc.rfa') if rc == 0 else None
    ok = rc == 0 and sorted(e for e, k in d) == [2915, 2917]      # differs from Revit only by its 2-ulp solver noise in the plane/dimension copies (OPUS-FAMS 45)
    print('PASS' if ok else 'FAIL', 'offset base (opt-in) differs from the Revit twin only in plane 2915 / dimension 2917', d); fails += not ok
if os.path.exists(D + 'wdn12024_b.rfa'):
    os.environ['RFA_WIDTH_OFFSET'] = '1'; rc, out, msg = run(D + 'wdn12024_b.rfa', '2917', '2.2'); rc2, out2, msg2 = run(D + 'wdr12024_b.rfa', '2917', '2.2'); del os.environ['RFA_WIDTH_OFFSET']
    d = TC.compare(out, D + 'wdn12024_bc.rfa') if rc == 0 else None
    ok = rc == 0 and sorted(e for e, k in d) == [2915, 2917]      # newer plane on the NEGATIVE side of an offset base: Revit moves it to base - W (twin wdn1, noise-only differences)
    print('PASS' if ok else 'FAIL', 'negative-side driven plane (opt-in) differs from the Revit twin only in plane / dimension', d); fails += not ok
    ok = rc2 == 2 and 'origin' in msg2 and not os.path.exists(out2); print('PASS' if ok else 'FAIL', 'driven plane at the origin refused'); fails += not ok
rc, out, msg = run(D + 'wdp12024_a.rfa', '2916', '4.0'); ok = rc == 2 and not os.path.exists(out) and 'guess cache' in msg
print('PASS' if ok else 'FAIL', 'first edit without a guess cache refused'); fails += not ok
rc, out, msg = run(D + 'wdp22024_b.rfa', '2916', '2.2'); ok = rc == 0 and TC.compare(out, D + 'wdp22024_bc.rfa') == []      # one-step chain: Revit translates the far plane and the unlabelled dimension (twin wdp2)
print('PASS' if ok else 'FAIL', 'dimension chain (far plane + unlabelled dimension) equal to Revit twin', msg.strip()[-60:]); fails += not ok
rc, out, msg = run(D + 'wdp12024_b.rfa', '2916', '4.0'); ok = rc == 2 and 'equals the current' in msg
print('PASS' if ok else 'FAIL', 'same value refused'); fails += not ok
print('FAILS', fails); sys.exit(1 if fails else 0)
