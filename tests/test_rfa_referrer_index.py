"""prime_id_occurrences (one numpy pass) must equal the per-id occurrences() scan for every known id, and referrer_classes must be unchanged
(c6x-opusfams 2026-12-02, item 49). Revit-made synthetic fixtures (local, skipped when absent): 8-byte ids (2024) and 4-byte ids (2022)."""
import os, sys, struct, time
H = os.path.dirname(os.path.abspath(__file__)); R = os.path.join(H, '..'); sys.path.insert(0, R); sys.path.insert(0, os.path.join(R, 'tools'))
from rvtballet import segedit as SE
import rfa_set_extrusion_end as T
fails = 0; ran = 0
for f, eid in (('~/scratch-c6xof/lock/lock_a.rfa', 2916), ('~/scratch-c6xof/pd/p2_two.rfa', 2916), ('~/scratch-c6xof/fx/fq2022_z0_a.rfa', 2815)):
    f = os.path.expanduser(f)
    if not os.path.exists(f): print('skip', os.path.basename(f)); continue
    ran += 1; s = SE.Session(f); ids = sorted(s.known_ids())
    t0 = time.time(); T.prime_id_occurrences(s); t1 = time.time()
    ref = SE.occurrences(s.sp, [struct.pack(s.ctx.IDF, e) for e in ids])
    bad = [e for e in ids if s.occ[e] != ref[struct.pack(s.ctx.IDF, e)]]
    print('PASS' if not bad else 'FAIL', '%s: %d ids, index equals per-id scan (%d mismatches, %.1fs)' % (os.path.basename(f), len(ids), len(bad), t1 - t0)); fails += bool(bad)
    s2 = SE.Session(f); s2.ids_occ(ids)      # reference referrer result with the per-id cache
    a, b = dict(T.referrer_classes(s, eid)), dict(T.referrer_classes(s2, eid))
    print('PASS' if a == b else 'FAIL', 'referrer classes unchanged %s' % a); fails += a != b
print('RESULT', 'PASS' if not fails and ran else ('SKIP' if not ran else 'FAIL')); sys.exit(1 if fails else 0)
