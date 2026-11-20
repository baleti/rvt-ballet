"""c6x-rvtwrite: clone-based ADD tools must refuse foreign bases (other year, other model) and write nothing. Uses local Autodesk samples under ~/rvt-research/corpus and the local witness files in ~/c6x-tmp/witness; skipped when absent."""
import os, subprocess, sys, tempfile
H = os.path.expanduser('~'); T = os.path.dirname(os.path.abspath(__file__)) + '/../tools/'
W = H + '/c6x-tmp/witness/'; C = H + '/rvt-research/corpus/'
hv, s25 = C + '2024/42_Snowdon_Towers_Sample_HVAC.rvt', C + '2025/49_Snowdon_Towers_Sample_Structural.rvt'
if not all(os.path.exists(p) for p in (W + 'text.rvt', W + 'sheet.rvt', hv, s25)): print('skip'); sys.exit(0)
d = tempfile.mkdtemp(); bad = 0
for base in (hv, s25):
    for tool, args in (('rvt_add_text_gen.py', [W + 'text.rvt', '1028040', '1', '1', 'hi']), ('rvt_add_sheet_gen.py', [W + 'sheet.rvt', '1028040'])):
        out = d + '/o.rvt'; r = subprocess.run([sys.executable, T + tool, base] + args + [out], capture_output=True, text=True)
        if r.returncode == 0 or os.path.exists(out): bad += 1; print('FAIL accepted foreign base', tool, os.path.basename(base))
print('ok' if not bad else 'FAILED'); sys.exit(1 if bad else 0)
