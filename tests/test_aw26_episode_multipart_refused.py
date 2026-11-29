"""rvt_aw_auto (c3x-opusdiag 2026-11-29, queue 99): the opt-in new-episode step (RVT_ADD_EPISODE / RVT_ADD26_FINISH) on a 2026 file with
several partition streams is the layout Revit 2026 reported as CorruptModel (VM cases103, Facades sample, no element edit). It must refuse
before any decode and write nothing, even with the lab switch RVT_ADD26_EXPERIMENT=1. Autodesk sample; skipped when absent. Cheap."""
import glob, hashlib, os, subprocess, sys, tempfile, pytest
H = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); T = os.path.join(H, 'tools', 'rvt_aw_auto.py')
S = sorted(glob.glob(os.path.expanduser('~/rvt-research/corpus/2026/58_*Facades.rvt')))
@pytest.mark.skipif(not S, reason='sample absent')
@pytest.mark.parametrize('sw', ['RVT_ADD_EPISODE', 'RVT_ADD26_FINISH'])
def test_multipartition_episode_refused(sw):
    sha = hashlib.sha256(open(S[0], 'rb').read()).hexdigest()
    o = os.path.join(tempfile.mkdtemp(), 'o.rvt')
    e = dict(os.environ, RVT_ADD26_EXPERIMENT='1', RVT_CORE_NOCACHE='1'); e[sw] = '1'
    r = subprocess.run([sys.executable, T, S[0], o, '0', '0', '10', '0', '10', '2026'], capture_output=True, text=True, env=e, timeout=600)
    assert r.returncode and 'single-partition' in r.stderr, r.stdout[-2000:] + r.stderr[-2000:]
    assert not os.listdir(os.path.dirname(o))
    assert hashlib.sha256(open(S[0], 'rb').read()).hexdigest() == sha
