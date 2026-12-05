"""c3x-opusjudge 2026-11-23: the lab COPY op (cp) must refuse a wall that is joined to other walls.
A byte clone keeps the source's join partners (EndInfo/JoinEndGStep/WallJoinTweak) at the new place, so the joins are
one-sided and stale. Autodesk rme_basic 2021: clone of wall 625406 (joined to 573596, 575883, 576044) = Revit 2021
CorruptModel; three single-variable repairs (header bbox, join partner swap, header deletion parent drop) gave no
Revit result (crash/hang). Revit's own copy re-joins at the new place, which the writer cannot derive yet.
Without the fix the writer builds the output (rf22/2021_wall.rvt); with it: exit 4, REFUSED, nothing written.
Slow (~4 min, file load); local Autodesk sample only."""
import os, subprocess, sys, tempfile
import pytest

SRC = os.path.expanduser('~/rvt-research/corpus/2021/28_rme_basic_sample_project.rvt')
ED = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'rvtedit.py')
pytestmark = pytest.mark.skipif(not os.path.exists(SRC), reason='local Autodesk rme_basic 2021 sample not present')


def test_cp_joined_wall_refused():
    with tempfile.TemporaryDirectory() as d:
        out = os.path.join(d, 'w.rvt')
        env = {k: v for k, v in os.environ.items() if k not in ('RVTEDIT_COPY_JOINED', 'RVTEDIT_COPY_FORCE')}
        r = subprocess.run([sys.executable, ED, SRC, out, 'cp:625406:0:60'], env=env,
                           capture_output=True, text=True, timeout=2400)
        assert r.returncode == 4, r.stdout[-400:] + r.stderr[-400:]
        assert 'is joined to wall(s) [573596, 575883, 576044]' in r.stderr, r.stderr[-400:]
        assert not os.path.exists(out) and not [f for f in os.listdir(d) if f.startswith('w.rvt')]
