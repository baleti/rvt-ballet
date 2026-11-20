"""walls owned (ElemTable +28) by a Family element are copies inside a family definition: the Revit API Wall collector does not list them. Counts below are the
Revit API ground truth (rvt-research/gt4 dumps) of two PUBLIC Autodesk samples; RVT_Q_WALLCOPY=0 restores the old over-listing (53 / 11). Walls owned by a Wall
(stacked / curtain children, 36 in the 2020 Commercial sample) must stay. Run: python -m pytest tests/test_fastquery_wallcopy.py"""
import glob, json, os, subprocess, sys
import pytest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CORPUS = os.path.expanduser('~/rvt-research/corpus')
CASES = (('2020', '20_Residential_Sample_Project.rvt', 49, 53, {201264, 205606, 205607, 205608}),
         ('2024', '47_Snowdon_Towers_Sample_Site.rvt', 10, 11, {1348115}),
         ('2020', '19_Commercial_Sample_Project.rvt', 93, 93, set()))


def walls(year, name, **env):
    fs = glob.glob(os.path.join(CORPUS, year, name))
    if not fs: pytest.skip('public corpus missing')
    r = subprocess.run([sys.executable, '-m', 'rvtballet.fastquery', 'walls', fs[0], '--json'], cwd=ROOT, env=dict(os.environ, **env), capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stderr[-300:]
    return {int(x['id']) for x in json.loads(r.stdout)}


@pytest.mark.parametrize('year,name,gt,old,extra', CASES)
def test_wall_copies_dropped(year, name, gt, old, extra):
    ids = walls(year, name)
    assert len(ids) == gt and not (ids & extra)
    assert len(walls(year, name, RVT_Q_WALLCOPY='0')) == old
