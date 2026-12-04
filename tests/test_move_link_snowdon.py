"""c5x-rvtlink: offline half of RvtLinkInstance move on Autodesk Snowdon samples (2025 and 2026 Structural, 2026 Plumbing).
Moves one link instance by +1 ft X through the product CLI on a COPY and requires: exit 0, 'verified: 0 unexpected differences', output file produced, original untouched.
VM verdicts (Revit readback origin 1,0,0, other links unchanged) are recorded in the ledger, not here. Heavy (4-5 GB RSS, 5-20 min): runs only with RVT_HEAVY=1 and when the local samples exist."""
import os, subprocess, shutil, tempfile, hashlib, pytest
HERE = os.path.dirname(os.path.abspath(__file__))
CLI = os.path.join(HERE, '..', 'bin', 'rvt-ballet')
CASES = [('~/rvt-research/corpus/2025/49_Snowdon_Towers_Sample_Structural.rvt', 576456),
         ('~/rvtfix/corpus/2026/55_Snowdon_Towers_Sample_Structural.rvt', 576456),
         ('~/rvtfix/corpus/2026/57_Snowdon_Towers_Sample_Plumbing.rvt', 1362429)]
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()

@pytest.mark.skipif(os.environ.get('RVT_HEAVY') != '1', reason='heavy: set RVT_HEAVY=1')
@pytest.mark.parametrize('src,eid', CASES)
def test_link_instance_move_offline(src, eid):
    src = os.path.expanduser(src)
    if not os.path.exists(src):
        src = src.replace(os.path.expanduser('~/'), '/srv/tank/archives/remote-host-scratch-2026-11-25/')   # remote-host archive
    if not os.path.exists(src): pytest.skip('sample absent')
    d = tempfile.mkdtemp()
    try:
        host = os.path.join(d, 'host.rvt'); out = os.path.join(d, 'out.rvt'); shutil.copy(src, host); h0 = sha(host)
        env = dict(os.environ, RVTBALLET_MOVE_ANY='1', RVTBALLET_SNAPSHOT_MEM_GB=os.environ.get('RVTBALLET_SNAPSHOT_MEM_GB', '6'))
        r = subprocess.run([CLI, 'edit', host, '--move', str(eid), '1', '0', '0', '-o', out], capture_output=True, text=True, env=env, timeout=3000)
        assert r.returncode == 0, (r.stdout + r.stderr)[-600:]
        assert 'verified: 0 unexpected differences' in r.stdout + r.stderr, (r.stdout + r.stderr)[-600:]
        assert os.path.getsize(out) > 0 and sha(host) == h0, 'original changed'
    finally:
        shutil.rmtree(d, ignore_errors=True)


@pytest.mark.skipif(os.environ.get('RVT_HEAVY') != '1', reason='heavy: set RVT_HEAVY=1')
def test_link_instance_move_chain_offline():
    """Second move applied to the first move's OUTPUT must also verify (no stale tables) and leave both inputs untouched."""
    src = os.path.expanduser(CASES[0][0]); eid = CASES[0][1]
    if not os.path.exists(src): pytest.skip('sample absent')
    d = tempfile.mkdtemp()
    try:
        host = os.path.join(d, 'host.rvt'); s1 = os.path.join(d, 's1.rvt'); s2 = os.path.join(d, 's2.rvt'); shutil.copy(src, host); h0 = sha(host)
        env = dict(os.environ, RVTBALLET_MOVE_ANY='1', RVTBALLET_SNAPSHOT_MEM_GB=os.environ.get('RVTBALLET_SNAPSHOT_MEM_GB', '6'))
        for a, b in ((host, s1), (s1, s2)):
            r = subprocess.run([CLI, 'edit', a, '--move', str(eid), '1', '0', '0', '-o', b], capture_output=True, text=True, env=env, timeout=3000)
            assert r.returncode == 0 and 'verified: 0 unexpected differences' in r.stdout + r.stderr, (r.stdout + r.stderr)[-600:]
        assert sha(host) == h0 and sha(s1) != sha(s2) != h0
    finally:
        shutil.rmtree(d, ignore_errors=True)
