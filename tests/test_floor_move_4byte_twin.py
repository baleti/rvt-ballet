"""# RVT_TEST_TIMEOUT=3000. Floor move on 4-byte-id files (2020 floor 163645, 2021/2022/2023 Autodesk Arch_Link sample floor 255165, +1 ft x) equals Revit's own
MoveElement (local twins opm_flmv20_163645 / opm_flmv2{1,2,3}_255165, offline Revit VM) field for field via tools/rvt_twin_move_compare.py, with
RVTBALLET_SKETCHMOVE_4B=1. In 2021/2022 the sketch line zone records are 18-byte stubs without fields that Revit leaves byte-equal; without
the stub skip in edit._move_roof the 2021 move is refused ('zone record ... has no bbox/origin fields'). Skip when the twins are absent."""
import os, sys, subprocess
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
T = os.path.expanduser(os.environ.get('FL4_TWINS', '~/c2x-diff/'))
cases = [(d, e) for d, e in (('opm_flmv20_163645', '163645'), ('opm_flmv21_255165', '255165'), ('opm_flmv22_255165', '255165'), ('opm_flmv23_255165', '255165')) if os.path.exists(T + d + '/after.rvt')]
if not cases: print('skip'); sys.exit(0)
env = dict(os.environ, RVTBALLET_SKETCHMOVE_4B='1', RVTBALLET_EDIT_BACKEND='rvtedit'); bad = []
for d, e in cases:
    p = subprocess.run([sys.executable, R + '/tools/rvt_twin_move_compare.py', T + d, e], env=env, capture_output=True, text=True)
    last = (p.stdout.strip().splitlines() or [''])[-1]
    print(d, last[:200])
    if p.returncode or last != 'OK': bad.append((d, last[:200], p.stderr[-300:]))
print('FAIL', bad) if bad else print('OK')
sys.exit(1 if bad else 0)
