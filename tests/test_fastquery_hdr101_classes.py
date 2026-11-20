"""sheets: ElementHeaders (viewport owners) from the SEL phase A 101 pass instead of a headers pass: output identical to the full scan() path (RVT_Q_HDR101_CLASSES=0) on PUBLIC Autodesk
samples (skipped when the corpus is absent), and the fast path returns the real list (not empty) on at least one sample per year tested.
Run: python -m pytest tests/test_fastquery_hdr101_classes.py"""
import os, subprocess, sys
import pytest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CORPUS = os.path.expanduser('~/rvt-research/corpus')
YEARS = {'2022': '32_Arch_Link_Model.rvt', '2024': '43_Snowdon_Towers_Sample_Structural.rvt', '2025': '48_Snowdon_Towers_Sample_HVAC.rvt',
         '2026': '55_Snowdon_Towers_Sample_Structural.rvt'}


def run(cmd, path, **env):
    r = subprocess.run([sys.executable, '-m', 'rvtballet.fastquery', cmd, path, '--json'], cwd=ROOT, env=dict(os.environ, **env),
                       capture_output=True, text=True, timeout=600)
    return r.returncode, r.stdout, r.stderr


@pytest.mark.parametrize('year', sorted(YEARS))
@pytest.mark.parametrize('cmd', ("sheets",))
def test_lg_fast_equals_scan(year, cmd):
    p = os.path.join(CORPUS, year, YEARS[year])
    if not os.path.exists(p): pytest.skip('public corpus missing')
    scan = run(cmd, p, RVT_Q_HDR101_CLASSES='0'); fast = run(cmd, p, RVT_Q_HDR101_CLASSES='1')
    assert 'Traceback' not in fast[2]
    assert (scan[0], scan[1]) == (fast[0], fast[1])
    if cmd == "sheets" and scan[0] == 0: assert len(scan[1].strip()) > 3
