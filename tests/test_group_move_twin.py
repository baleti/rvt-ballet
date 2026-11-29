"""c7x-opusmoves 2026-11-29 (queue 6): model group move by rule (opt-in RVTBALLET_ENABLE_GROUPMOVE=1). Revit 2024 twin c7grpmv24c (synthetic
2024 writer_example scene: NewGroup of the unhosted FamilyInstances 301563+301564 -> group 301789, then Revit's MoveElement +1 ft x) changes
exactly the group and its 2 members, every value +d (member placements, group Trf.m_or x2 + reference Plane.m_origin x3, header outline, zone
GRep boxes). Ours must equal it (tools/rvt_twin_move_compare.py: changed set + every double of records/headers/zone caches); without the
opt-in the group move stays refused. Skips when the local twin dir is absent."""
import os, sys, subprocess
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); D = os.path.expanduser('~/c2x-diff/c7grpmv24c')
if not os.path.isdir(D): print('skip'); sys.exit(0)
base = dict(os.environ, RVTBALLET_EDIT_BACKEND='rvtedit', RVT_CORE_NOCACHE='1')
for k in ('RVTBALLET_MOVE_ANY', 'RVTBALLET_ENABLE_GROUPMOVE'): base.pop(k, None)
run = lambda env: subprocess.run([sys.executable, os.path.join(R, 'tools/rvt_twin_move_compare.py'), D, '301789', '1', '0', '0'], env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL)
r = run(dict(base, RVTBALLET_ENABLE_GROUPMOVE='1'))
print(r.stdout[-400:]); assert r.returncode == 0 and r.stdout.rstrip().endswith('OK') and 'changed [301563, 301564, 301789]' in r.stdout, (r.stdout[-400:], r.stderr[-400:])
r = run(base)
assert r.returncode != 0 and 'EditError' in r.stderr, 'group move accepted without the opt-in'
print('group move == Revit twin OK; refused without opt-in OK')
