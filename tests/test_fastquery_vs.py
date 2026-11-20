"""views / sheet-sets fast path (views_sets(): decodes only view, group and ViewSheetSet records): output identical to the full scan() path (RVT_Q_VS=0) on PUBLIC Autodesk
samples (skipped when the corpus is absent), and the fast path returns the real list (not empty) on at least one sample per year tested.
Run: python -m pytest tests/test_fastquery_vs.py"""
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
@pytest.mark.parametrize('cmd', ("views", "sheet-sets"))
def test_lg_fast_equals_scan(year, cmd):
    p = os.path.join(CORPUS, year, YEARS[year])
    if not os.path.exists(p): pytest.skip('public corpus missing')
    scan = run(cmd, p, RVT_Q_VS='0'); fast = run(cmd, p, RVT_Q_VS='1')
    assert 'Traceback' not in fast[2]
    assert (scan[0], scan[1]) == (fast[0], fast[1])
    if cmd == "views" and scan[0] == 0: assert len(scan[1].strip()) > 3
