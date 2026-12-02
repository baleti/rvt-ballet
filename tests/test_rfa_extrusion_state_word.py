"""rfa_set_extrusion_end must not write a deep extrusion edit: Revit rewrites a state word in the Z item (bytes 156..159 of the 3060-byte layout) with the depth
(Revit 2024 twins, 3x5 profile, start 0.4: depth 3.6..5.6 -> top byte 0x08, 7.6/9.6 -> 0x01) and the tool does not. Before the 2026-12-02 guard the tool accepted
depth 1.3 -> 3.6 / 7.6 and wrote a Z item that differs from Revit's own result (stale word). Now: refused, nothing written; a shallow edit is still accepted and
byte-equal to Revit. Fixtures are Revit-made synthetic families (local, skipped when absent): ~/scratch-c6xof/fx/fe2024_small_a.rfa (+_b), ~/scratch-c6xof/extscan/fth*_rv.rfa."""
import os, sys, struct, tempfile
H = os.path.dirname(os.path.abspath(__file__)); R = os.path.join(H, '..'); sys.path.insert(0, R); sys.path.insert(0, os.path.join(R, 'tools'))
from rvtballet import segedit as SE
import rfa_set_extrusion_end as T
FX = os.path.expanduser('~/scratch-c6xof/fx'); XS = os.path.expanduser('~/scratch-c6xof/extscan'); EID = 2916


def zbody(p):
    s = SE.Session(p); t = s.template(EID); W = s.ctx.W; zk = t['_zk']; L = struct.unpack('<I', s.J.get(zk + W + 4, 4))[0]; return s.J.get(zk + W + 8, L)


src = os.path.join(FX, 'fe2024_small_a.rfa')
if not os.path.exists(src): print('skip (fixtures absent)'); sys.exit(0)
fails = 0
with tempfile.TemporaryDirectory() as td:
    for new, twin in ((4.0, 'fth4p0_rv.rfa'), (8.0, 'fth8p0_rv.rfa')):
        tw = os.path.join(XS, twin); out = os.path.join(td, twin)
        if os.path.exists(tw): assert zbody(tw)[159] & 0x09, 'twin %s lost its state bit' % twin
        rc = T.main([src, out, str(EID), str(new)])
        ok = rc == 2 and not os.path.exists(out)
        if not ok and os.path.exists(tw): print('  output Z equals Revit twin:', zbody(out) == zbody(tw))
        print('PASS' if ok else 'FAIL', 'deep edit to end %s refused' % new); fails += not ok
    f6 = os.path.expanduser('~/c5x-link/fl/fe6_start_b.rfa')      # Revit-made, z 0.9..1.7: end 3.7 = depth 2.8 (inside the depth envelope) but Z above the measured clear range
    if os.path.exists(f6):
        p2 = os.path.join(td, 'hi.rfa'); ok = T.main([f6, p2, str(EID), '3.7']) == 2 and not os.path.exists(p2)
        print('PASS' if ok else 'FAIL', 'end 3.7 at depth 2.8 (Z above measured range) refused'); fails += not ok
    m1 = os.path.expanduser('~/scratch-c6xof/sw/sb_p1_e15.rfa')      # Revit-saved, start -1.0, end -0.5 (byte 0x04): inside the old [-2, 3.5] box and depth guard, on no measured segment
    if os.path.exists(m1):      # (fail-closed: start -6 already flips bits at end 3.5, start -1 is measured only at ends -0.5 and 3.52..7)
        p3 = os.path.join(td, 'm1.rfa'); ok = T.main([m1, p3, str(EID), '-0.2']) == 2 and not os.path.exists(p3)
        print('PASS' if ok else 'FAIL', 'start -1.0 end -0.5 -> -0.2 (unmeasured line) refused'); fails += not ok
    big = os.path.join(FX, 'fe2024_big_b.rfa')      # source already carries 0x01
    if os.path.exists(big):
        out = os.path.join(td, 'big.rfa'); ok = T.main([big, out, str(EID), '9.0']) == 2 and not os.path.exists(out)
        print('PASS' if ok else 'FAIL', 'source with state bit 0x01 refused'); fails += not ok
    b = os.path.join(FX, 'fe2024_small_b.rfa')      # shallow control: depth 1.3 -> 0.6, Revit keeps the word
    if os.path.exists(b):
        # Revit re-derives start/depth here with different last-bit rounding (offsets 48/96 and the depth slots): compare those doubles within 4 ulp, every other byte exactly
        out = os.path.join(td, 'small.rfa'); ok = T.main([src, out, str(EID), '1.0']) == 0
        if ok:
            zo, zb = bytearray(zbody(out)), bytearray(zbody(b)); ok = len(zo) == len(zb)
            for o in (48, 96) + T.SLOTS:
                if not ok: break
                u, v = struct.unpack_from('<q', zo, o)[0], struct.unpack_from('<q', zb, o)[0]; ok = abs(u - v) <= 4; zo[o:o + 8] = zb[o:o + 8]
            ok = ok and zo == zb
        print('PASS' if ok else 'FAIL', 'shallow edit accepted, Z equal to Revit (doubles within 4 ulp)'); fails += not ok
print('RESULT', 'FAIL' if fails else 'PASS'); sys.exit(1 if fails else 0)
