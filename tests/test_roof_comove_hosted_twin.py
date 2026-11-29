"""c7x-opusmoves 2026-11-29 (queue 45): roof move with its one hosted FamilyInstance (opt-in RVTBALLET_ROOF_COMOVE=1, 4-byte files also
RVTBALLET_SKETCHMOVE_4B=1). Revit-made twins c7rfmv2021/2022/2023 (Revit's own NewFootPrintRoof on the Autodesk templates, then MoveElement +1 ft x):
18 elements change (roof, sketch, plane, 4 lines, 10 sketch dims, the hosted instance). Ours must equal Revit (tools/rvt_twin_move_compare.py OK);
without the opt-in the move is refused ('hosts elements'). Skips when the local twin dirs are absent."""
import os, sys, subprocess
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
CASES = [('c7rfmv2021', 297060), ('c7rfmv2022', 299040), ('c7rfmv2023', 300539)]
base = dict(os.environ, RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_SKETCHMOVE_4B='1', RVT_CORE_NOCACHE='1'); base.pop('RVTBALLET_MOVE_ANY', None)
ran = 0
for d, rid in CASES:
    D = os.path.expanduser('~/c2x-diff/' + d)
    if not os.path.isdir(D): print('skip', d); continue
    run = lambda env: subprocess.run([sys.executable, os.path.join(R, 'tools/rvt_twin_move_compare.py'), D, str(rid)], env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL)
    off = dict(base); off.pop('RVTBALLET_ROOF_COMOVE', None); r0 = run(off)
    assert r0.returncode != 0 and 'hosts elements' in r0.stderr, (d, r0.stdout[-300:], r0.stderr[-300:])
    r = run(dict(base, RVTBALLET_ROOF_COMOVE='1'))
    print(d, r.stdout.strip()[-200:]); assert r.returncode == 0 and r.stdout.strip().endswith('OK') and str(rid + 15) in r.stdout, r.stderr[-400:]
    ran += 1
print('roof + hosted instance co-move == Revit twins: %d/%d' % (ran, len(CASES)))
