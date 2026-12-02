"""(2026-12-02 item 38g: the tool now follows rfa_set_extrusion_end.zstate_model and admits start edits whose byte the model keeps unchanged; those must equal Revit twins.)
rfa_set_extrusion_start must refuse a start edit that crosses the Z state word rules Revit applies (rfa_set_extrusion_end b3c8412): start + end changing
sign (0x04 bit), a depth over 2.9 ft before or after (0x08 / 0x01 bits seen from depth 3.6), a source carrying those bits. Before 2026-12-02 the tool had none
of these guards and wrote such edits with a stale word. Revit-made synthetic fixtures (local, skipped when absent): ~/scratch-c6xof/fx/fe2024_{small_a,big_b,neg_a}.rfa."""
import os, sys, tempfile
H = os.path.dirname(os.path.abspath(__file__)); R = os.path.join(H, '..'); sys.path.insert(0, R); sys.path.insert(0, os.path.join(R, 'tools'))
import rfa_set_extrusion_start as T
FX = os.path.expanduser('~/scratch-c6xof/fx'); EID = 2916
cases = [
         ('fe2024_big_b.rfa', 0.6, 'source depth 9.6 (state bit 0x01)'), ('fe2024_neg_a.rfa', -2.5, 'source start + end < 0 (state bit 0x04)')]
fails = 0
with tempfile.TemporaryDirectory() as td:
    for k, (f, new, what) in enumerate(cases):
        p = os.path.join(FX, f)
        if not os.path.exists(p): print('skip', what); continue
        out = os.path.join(td, '%d.rfa' % k); ok = T.main([p, out, str(EID), str(new)]) == 2 and not os.path.exists(out)
        print('PASS' if ok else 'FAIL', 'refused:', what); fails += not ok
    import struct
    from rvtballet import segedit as SE
    def zb(f):
        s = SE.Session(f); t = s.template(EID); W = s.ctx.W; zk = t['_zk']; L = struct.unpack('<I', s.J.get(zk + W + 4, 4))[0]; return s.J.get(zk + W + 8, L)
    def ulpeq(a, b):
        return len(a) == len(b) and all(any(j >= 0 and j + 8 <= len(a) and 0 < abs(struct.unpack_from('<q', a, j)[0] - struct.unpack_from('<q', b, j)[0]) <= 4 for j in range(i - 7, i + 1)) for i in range(len(a)) if a[i] != b[i])
    ST = os.path.expanduser('~/scratch-c6xof/st/')      # Revit 2024 twins: StartOffset set via the API on fe2024_small_a (end 1.7), 2026-12-02
    for k, v in ((0, -1.5), (1, 0.6), (2, 0.1), (3, -0.2), ('2_a', -2.0), ('2_b', -3.0)):      # st2_*: byte changes 0x00 -> 0x04 (sign), written by the model
        src, tw = os.path.join(FX, 'fe2024_small_a.rfa'), os.path.join(ST, ('st%s.rfa' % k) if isinstance(k, str) else ('st_%d.rfa' % k))
        if not (os.path.exists(src) and os.path.exists(tw)): print('skip twin', v); continue
        out = os.path.join(td, 't%s.rfa' % k); ok = T.main([src, out, str(EID), repr(v)]) == 0 and ulpeq(zb(out), zb(tw))
        print('PASS' if ok else 'FAIL', 'start 0.4 -> %r equals Revit twin' % v); fails += not ok
    sbf = os.path.expanduser('~/scratch-c6xof/sw/sb_p0_e3.rfa')      # start 0.4 -> 1.5 at end 3.58: cell 0 -> 1 (0x08), no Revit start twin for a cell change: refused
    if os.path.exists(sbf):
        out = os.path.join(td, 'cell.rfa'); ok = T.main([sbf, out, str(EID), '1.5']) == 2 and not os.path.exists(out)
        print('PASS' if ok else 'FAIL', 'refused: start edit changing the Z state cell'); fails += not ok
    p = os.path.join(FX, 'fe2024_small_a.rfa')
    if os.path.exists(p):      # shallow control still accepted (depth 1.3 -> 1.1)
        out = os.path.join(td, 'c.rfa'); ok = T.main([p, out, str(EID), '0.6']) == 0
        print('PASS' if ok else 'FAIL', 'shallow start edit accepted'); fails += not ok
print('RESULT', 'FAIL' if fails else 'PASS'); sys.exit(1 if fails else 0)
