"""# RVT_TEST_TIMEOUT=3600
c2x-opusmoves 2026-12-03: ProfileRoof delete on Revit 2025/2026 and Floor delete on 2025 are enabled after VM judge1 strict PASS on 3 template
files per year (Construction, Precast CHS, Precast CSY; Revit-made elements via rvt_diff_vm addroof / addroofbasic / addfloor; Sloped Glazing
and basic compound roofs), with Revit's own delete set == ours (q129). On 2025 the Precast basic roof delete empties a compressed member:
the member is dropped by default on 2024 and 2025 files (2025: 3 VM witnesses; 2024: 4, q141/q142), RVTBALLET_DROP_EMPTY_MEMBERS=0 restores the clean refusal.
Every case runs without research overrides, each in a child process (the 16 MB bases need ~3.5 GB)."""
import os, sys, subprocess, tempfile
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
CHILD = r'''
import os, sys
from rvtballet import edit
f, rid = sys.argv[1], int(sys.argv[2])
from rvtballet import save
src = open(f, 'rb').read()
try: out, gone = edit.apply_full(src, [edit.validate_op({'op': 'delete', 'eid': rid})]); print('ACCEPT', rid in gone, len(gone), 'empty_member=%s' % (save._empty_members_new(bytes(out), src) or None))
except edit.EditError as e: print('REFUSE', str(e)[:300])
'''
# (label, base, element id, extra env, expected first word of the child's verdict, '|'-separated substrings that must all appear)
CASES = [('roof glazing 2026', '~/c2x-diff/c2rf26/after.rte', 303689, {}, 'ACCEPT', 'True|empty_member=None'),
         ('roof glazing 2025', '~/c2x-diff/c2rf25/after.rte', 302646, {}, 'ACCEPT', 'True|empty_member=None'),
         ('roof basic CHS 2025 (member drop)', '~/c2x-diff/c2rbh25/after.rte', 759531, {}, 'ACCEPT', 'True|empty_member=None'),
         ('roof basic CHS 2025, drop off (save gate refuses it)', '~/c2x-diff/c2rbh25/after.rte', 759531, {'RVTBALLET_DROP_EMPTY_MEMBERS': '0'}, 'ACCEPT', 'True|empty_member=Partitions'),
         ('floor CHS 2025', '~/c2x-diff/c2flh25/after.rte', 759531, {}, 'ACCEPT', 'True|empty_member=None'),
         ('roof basic CHS 2024 (member drop, q142)', '~/c2x-diff/c2rbh24/after.rte', 753997, {}, 'ACCEPT', 'True|empty_member=None'),
         ('roof basic CHS 2024, drop off', '~/c2x-diff/c2rbh24/after.rte', 753997, {'RVTBALLET_DROP_EMPTY_MEMBERS': '0'}, 'ACCEPT', 'True|empty_member=Partitions')]
env0 = {k: v for k, v in os.environ.items() if k not in ('RVTBALLET_DELETE_ANY', 'RVTBALLET_DELETE_YEAR_ANY', 'RVTBALLET_DROP_EMPTY_MEMBERS')}
_T = tempfile.mkdtemp()
env0.update(SAVEGATE_JOURNAL=_T + '/j', SAVEGATE_CACHE=_T + '/c', RVTBALLET_SNAPSHOT_CACHE=_T + '/snap', RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_ENABLE_DELETE='1', RVT_CORE_NOCACHE='1',
            PYTHONPATH=os.pathsep.join([R] + [os.path.expanduser(p) for p in ('~/rvt-research', '~/rvt-research/write-lab')]))
ran = bad = 0
for label, f, rid, extra, want, sub in CASES:
    f = os.path.expanduser(f)
    if not os.path.exists(f): print('skip', label); continue
    r = subprocess.run([sys.executable, '-c', CHILD, f, str(rid)], capture_output=True, text=True, env=dict(env0, **extra))
    v = (r.stdout.strip().splitlines() or ['NONE ' + r.stderr[-300:]])[-1]
    ok = v.startswith(want) and all(x in v for x in sub.split('|')); ran += 1; bad += not ok
    print('OK ' if ok else 'FAIL', label, '->', v[:300], flush=True)
if bad: sys.exit(1)
print('OK' if ran else 'skip')
