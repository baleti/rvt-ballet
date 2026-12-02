"""Exit code 6: a memory cap far below what the read needs gives a clear refusal, nothing usable written (local 2017 sample, skipped without it)."""
import glob, os, resource, subprocess, sys, pytest


def test_exit6_under_address_space_cap(tmp_path):
    src = (sorted(glob.glob(os.path.expanduser('~/rvtfix/corpus/2017/*rst_basic*.rvt'))) or [None])[0]
    if not src: pytest.skip('needs the local 2017 sample')
    cap = 1000 * 1000 * 1000
    root = os.path.join(os.path.dirname(__file__), '..')
    p = subprocess.run([sys.executable, 'bin/rvt-extract', '--only', 'families', '--out', str(tmp_path / 'o'), src], cwd=root, capture_output=True, text=True,
                       preexec_fn=lambda: resource.setrlimit(resource.RLIMIT_AS, (cap, cap)), env=dict(os.environ, RVT_CORE_NOCACHE='1'))
    assert p.returncode == 6, (p.returncode, p.stderr[-300:])
    assert 'out of memory' in p.stderr
    assert not list((tmp_path / 'o').rglob('*.rfa'))
