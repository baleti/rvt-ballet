import os, tempfile, shutil, pytest
from rvtx import cli

@pytest.mark.skipif(not hasattr(os, 'geteuid') or os.geteuid() == 0, reason='needs non-root posix')
def test_readonly_out_parent_refused_nothing_written(capsys):
    d = tempfile.mkdtemp(); ro = os.path.join(d, 'ro'); os.mkdir(ro)
    src = os.path.join(d, 'p.rvt'); open(src, 'wb').write(b'x' * 64)
    os.chmod(ro, 0o555)
    try:
        assert cli.main([src, '--out', os.path.join(ro, 'o')]) == 2
        assert 'nothing written' in capsys.readouterr().err
        assert os.listdir(ro) == []
    finally:
        os.chmod(ro, 0o755); shutil.rmtree(d)
