"""tools/rvt_upgrade.py (Save As newer year by schema translation) is a LAB tool: its translation FAILS in Revit 2023 (CorruptModel,
~/demo-state/UPGRADE-EXPERIMENT.md). By default it must refuse before reading anything, write no output and leave every input
byte-identical; in lab mode a bad input must still leave no output file. Synthetic inputs only."""
import os, subprocess, sys, hashlib
import pytest

TOOL = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools', 'rvt_upgrade.py')


def _inputs(tmp_path):
    src, ref, pkl = tmp_path / 'src.rvt', tmp_path / 'ref.rvt', tmp_path / 'd.pkl'
    src.write_bytes(os.urandom(8192)); ref.write_bytes(os.urandom(8192)); pkl.write_bytes(b'not a pickle')
    return src, ref, pkl, tmp_path / 'out.rvt'


def _digest(*ps): return [hashlib.sha256(p.read_bytes()).hexdigest() for p in ps]


def _run(args, lab):
    env = {k: v for k, v in os.environ.items() if k != 'RVT_UPGRADE_LAB'}
    if lab is not None: env['RVT_UPGRADE_LAB'] = lab
    return subprocess.run([sys.executable, TOOL] + [str(a) for a in args], env=env, capture_output=True, text=True, timeout=300)


@pytest.mark.parametrize('lab', [None, '0', '', 'yes', '1 '])
def test_refused_by_default(tmp_path, lab):
    src, ref, pkl, out = _inputs(tmp_path)
    before = _digest(src, ref, pkl)
    r = _run([src, ref, pkl, out], lab)
    assert r.returncode != 0 and 'REFUSED' in r.stderr
    assert not out.exists() and _digest(src, ref, pkl) == before
    assert sorted(os.listdir(tmp_path)) == ['d.pkl', 'ref.rvt', 'src.rvt']


def test_refused_in_place_target(tmp_path):
    """OUT == SRC (an in-place 'upgrade') must not touch the source by default."""
    src, ref, pkl, _ = _inputs(tmp_path)
    before = _digest(src)
    r = _run([src, ref, pkl, src], None)
    assert r.returncode != 0 and _digest(src) == before


def test_lab_bad_input_leaves_no_output(tmp_path):
    src, ref, pkl, out = _inputs(tmp_path)
    before = _digest(src, ref, pkl)
    r = _run([src, ref, pkl, out], '1')
    assert r.returncode != 0
    assert not out.exists() and _digest(src, ref, pkl) == before
