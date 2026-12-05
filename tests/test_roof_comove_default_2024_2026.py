"""c7x-opusmoves 2026-12-05 (queue 151): roof + one hosted FamilyInstance co-move is DEFAULT ON for 2024-2026 (8-byte) files.
Evidence: judge1 strict VM PASS on 9 Revit-made glazing roofs hosting 1 curtain panel: Construction 2024/2025/2026 (q150) and Precast
CHS + CSY 2024/2025/2026 (q151); the panel and sketch lines equal the Revit-made twin. 4-byte years (2021-2023) stay opt-in
(RVTBALLET_ROOF_COMOVE=1); RVTBALLET_ROOF_COMOVE=0 disables. This test, WITHOUT any env opt-in, moves the roof on one local base per
year and requires the output bytes to equal the VM-PASS output of q151 (before the flip: refused 'hosts elements').
Skips when the local twin bases are absent (they are built on Autodesk templates, kept local)."""
import os, sys, hashlib, subprocess, tempfile
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
W = os.path.expanduser('~/c3x-opusmoves-work/q151')
CASES = [('c2rfy24', 743455), ('c2rfh25', 759531), ('c2rfy26', 754300)]
env = dict(os.environ, RVT_CORE_NOCACHE='1', RVTPLAT_MEM_GB=os.environ.get('RVTPLAT_MEM_GB', '3.7'))
for k in ('RVTBALLET_ROOF_COMOVE', 'RVTBALLET_MOVE_ANY'): env.pop(k, None)
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
ran = 0
for t, rid in CASES:
    B = os.path.expanduser('~/c2x-diff/%s/after.rte' % t); ref = os.path.join(W, 'mv_%s.rte' % t)
    if not (os.path.isfile(B) and os.path.isfile(ref)): print('skip', t); continue
    h0 = sha(B); o = tempfile.mktemp(suffix='.rte', prefix='rfco-')
    r = subprocess.run([sys.executable, '-c', 'from rvtballet.cli import main; main()', 'edit', B, '--move', str(rid), '1', '0', '0', '-o', o],
                       cwd=R, env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL)
    assert sha(B) == h0, (t, 'input changed')
    assert os.path.isfile(o), (t, 'refused by default', (r.stdout + r.stderr)[-400:])
    assert sha(o) == sha(ref), (t, 'output differs from the VM-PASS bytes')
    os.unlink(o); ran += 1; print(t, 'default co-move == VM-PASS output')
    off = subprocess.run([sys.executable, '-c', 'from rvtballet.cli import main; main()', 'edit', B, '--move', str(rid), '1', '0', '0', '-o', o],
                         cwd=R, env=dict(env, RVTBALLET_ROOF_COMOVE='0'), capture_output=True, text=True, stdin=subprocess.DEVNULL)
    assert not os.path.isfile(o) and 'hosts elements' in (off.stdout + off.stderr), (t, 'RVTBALLET_ROOF_COMOVE=0 must refuse')
print('roof co-move default 2024-2026: %d/%d' % (ran, len(CASES)))
