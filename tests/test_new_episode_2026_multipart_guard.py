"""c3x-opusdiag 2026-11-29 (queue 101): rvt_new_episode refuses, before writing anything, every 2026 multi-partition layout that Revit
did not open: partial rename-up sets (VM cases103 CorruptModel on the 2026 Facades sample: rename only, f1 bump without rename, rename without
bump, plain) and the full rename-up set on a 2-partition seed (VM cases97/102: 107 unusable families). The full set on the 4-partition
Electrical sample (VM cases94/95 PASS) and single-partition / pre-2026 seeds are not affected by the guard. Local Autodesk samples; fast."""
import os, sys, subprocess, tempfile, pytest
T = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools')
C = os.path.expanduser('~/rvt-research/corpus/')
FAC, ELE, HVAC26, HVAC25 = C + '2026/58_Snowdon_Towers_Sample_Facades.rvt', C + '2026/56_Snowdon_Towers_Sample_Electrical.rvt', C + '2026/54_Snowdon_Towers_Sample_HVAC.rvt', C + '2025/48_Snowdon_Towers_Sample_HVAC.rvt'
FULL = dict(EP_RENAME_NEWEST='1', EP_BUMP_F1_FROM='1121')
CASES = [(FAC, {}, True), (FAC, dict(EP_RENAME_NEWEST='1', EP_ONLY_RENAME='1'), True), (FAC, dict(EP_BUMP_F1_FROM='1121'), True),
         (FAC, dict(EP_RENAME_NEWEST='1'), True), (FAC, FULL, True), (ELE, {}, True), (ELE, dict(EP_RENAME_NEWEST='1', EP_BUMP_F1_FROM='1260'), False),
         (HVAC26, {}, False), (HVAC25, {}, False)]

def _guard(seed, env):
    code = 'import sys; sys.path[:0]=[%r]; import rvt_new_episode as m; m._multi26_guard(%r); print("GUARD-OK")' % (os.path.abspath(T), seed)
    e = {k: v for k, v in os.environ.items() if not k.startswith('EP_')}; e.update(env)
    return subprocess.run([sys.executable, '-c', code], capture_output=True, text=True, env=e, timeout=300)

@pytest.mark.parametrize('seed,env,refused', CASES)
def test_guard(seed, env, refused):
    if not os.path.exists(seed): pytest.skip('sample absent')
    r = _guard(seed, env); out = r.stdout + r.stderr
    if refused: assert r.returncode != 0 and 'REFUSED' in out and 'GUARD-OK' not in out, out
    else: assert r.returncode == 0 and 'GUARD-OK' in out, out

def test_cli_refuses_and_writes_nothing():
    if not os.path.exists(FAC): pytest.skip('sample absent')
    o = os.path.join(tempfile.mkdtemp(), 'o.rvt'); e = {k: v for k, v in os.environ.items() if not k.startswith('EP_')}; e.update(FULL)
    r = subprocess.run([sys.executable, os.path.join(T, 'rvt_new_episode.py'), FAC, FAC, o], capture_output=True, text=True, env=e, timeout=300)
    assert r.returncode != 0 and 'REFUSED' in r.stdout + r.stderr and not os.path.exists(o)

def test_lab_escape_hatch():
    if not os.path.exists(FAC): pytest.skip('sample absent')
    assert 'GUARD-OK' in _guard(FAC, dict(EP_LAB_UNSAFE='1')).stdout
