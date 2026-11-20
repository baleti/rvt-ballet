"""cold queries on inputs that are not a Revit file: empty, text, random bytes, a DWG-like header, a CFB signature with a bad header, a directory.
Synthetic data only. Required: exit 1 (2 for a directory: 'no such file'), ONE-line message, empty stdout, no Traceback, for every command class
(scan path, collect path, sheets). Run: python -m pytest tests/test_fastquery_bad_input.py"""
import os, subprocess, sys
import pytest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CASES = {
    'empty': b'',
    'text': b'hello this is not a revit file\n',
    'random': bytes((i * 131 + 7) % 256 for i in range(100000)),
    'dwg': b'AC1032' + bytes((i * 37) % 256 for i in range(50000)),
    'cfbhead': b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1' + bytes(5000),
}


def run(cmd, path):
    r = subprocess.run([sys.executable, '-m', 'rvtballet.fastquery', cmd, path, '--json'], cwd=ROOT, capture_output=True, text=True, timeout=120)
    return r.returncode, r.stdout, r.stderr


@pytest.mark.parametrize('cmd', ('sheets', 'walls', 'levels', 'views', 'doors'))
@pytest.mark.parametrize('name', sorted(CASES))
def test_not_a_revit_file(tmp_path, name, cmd):
    p = str(tmp_path / (name + '.rvt')); open(p, 'wb').write(CASES[name])
    rc, out, err = run(cmd, p)
    assert rc == 1, (rc, err[-300:])
    assert out == '' and 'Traceback' not in err
    assert len(err.strip().splitlines()) == 1 and 'not a complete .rvt' in err


def test_directory(tmp_path):
    d = tmp_path / 'dir.rvt'; d.mkdir()
    rc, out, err = run('sheets', str(d))
    assert rc == 2 and out == '' and 'Traceback' not in err
