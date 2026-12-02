"""Family geometry lab tools refuse constrained elements (c6x-opusfams 2026-12-02, OPUS-FAMS 41). Revit-made synthetic fixtures, local, skipped when absent:
  ~/scratch-c6xof/lock/lock_a.rfa: extrusion 2916 top face locked to a reference plane (Alignment record). Revit's own end edit (lock_b) moves the locked plane
  too; our edit cannot, so rfa_set_extrusion_end must refuse (before 2026-12-02 it accepted: no ParamIdPair on this extrusion).
  ~/scratch-c6xof/fx/fq2022_z0_a.rfa: 4-byte ids, the blend id value also appears as plain data in unrelated records: no false referrer."""
import os, sys, tempfile
H = os.path.dirname(os.path.abspath(__file__)); R = os.path.join(H, '..'); sys.path.insert(0, R); sys.path.insert(0, os.path.join(R, 'tools'))
from rvtballet import segedit as SE
import rfa_set_extrusion_end as T
fails = 0
def check(ok, what):
    global fails
    print('PASS' if ok else 'FAIL', what); fails += not ok
with tempfile.TemporaryDirectory() as td:
    f = os.path.expanduser('~/scratch-c6xof/lock/lock_a.rfa')
    if os.path.exists(f):
        before = open(f, 'rb').read(); out = os.path.join(td, 'l.rfa'); rc = T.main([f, out, '2916', '2.5'])
        check(rc == 2 and not os.path.exists(out) and open(f, 'rb').read() == before, 'locked-alignment extrusion refused by rfa_set_extrusion_end')
    f = os.path.expanduser('~/scratch-c6xof/ld/ld_a.rfa')      # label-driven: dimension labelled H drives plane 'Top', extrusion top locked to it (Revit's edit ld_b changes 9 records)
    if os.path.exists(f):
        import rfa_set_driving_param as D
        before = open(f, 'rb').read()
        for nm, fn in (('end', lambda o: T.main([f, o, '2916', '3.0'])), ('driving param', lambda o: D.main([f, o, '2916', '3.0']))):
            out = os.path.join(td, 'ld.rfa'); rc = fn(out)
            check(rc == 2 and not os.path.exists(out) and open(f, 'rb').read() == before, 'label-driven extrusion refused by %s tool' % nm)
    f = os.path.expanduser('~/scratch-c6xof/is/s_a.rfa')      # item 57: ExtS drives Extrusion Start; the start tool must refuse for the association, not by a value collision
    if os.path.exists(f):
        import io, contextlib, rfa_set_extrusion_start as ST
        before = open(f, 'rb').read(); out = os.path.join(td, 's.rfa'); buf = io.StringIO()
        with contextlib.redirect_stdout(buf): rc = ST.main([f, out, '2916', '0.9'])
        check(rc == 2 and 'ParamIdPair' in buf.getvalue() and not os.path.exists(out) and open(f, 'rb').read() == before, 'start-associated extrusion refused by the start tool (association guard)')
    f = os.path.expanduser('~/scratch-c6xof/ba/ba_a.rfa')      # item 57: BTop drives the blend top (Revit 2024); refused for the association, not by the header-size guard
    if os.path.exists(f):
        import io, contextlib, rfa_move_blend_z as BZ
        before = open(f, 'rb').read(); out = os.path.join(td, 'b.rfa'); buf = io.StringIO()
        with contextlib.redirect_stdout(buf): rc = BZ.main([f, out, '2917', '1.0', '2.3'])
        check(rc == 2 and 'ParamIdPair' in buf.getvalue() and not os.path.exists(out) and open(f, 'rb').read() == before, 'parameter-driven blend refused by the blend tool (association guard)')
    f = os.path.expanduser('~/scratch-c6xof/fx/fq2022_z0_a.rfa')
    if os.path.exists(f):
        rc_ = T.referrer_classes(SE.Session(f), 2815)
        check(set(rc_) <= T.REFERRER_OK, '2022 blend: no false referrers from 4-byte id collisions (%s)' % dict(rc_))
print('RESULT', 'FAIL' if fails else 'PASS'); sys.exit(1 if fails else 0)
