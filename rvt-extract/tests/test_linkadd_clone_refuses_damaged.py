"""c1x-rvtlink 152: rvt_linkadd_clone refuses a source with a CRC/ECC-damaged block (needs LINKADD_SRC, the la host, and ~/src/rvt-ballet). Opt-in like the other clone tests."""
import os, subprocess, sys, pytest
SRC = os.environ.get('LINKADD_SRC'); INST = os.environ.get('LINKADD_INST')
pytestmark = pytest.mark.skipif(not (SRC and INST and os.path.exists(SRC)), reason='opt-in: LINKADD_SRC / LINKADD_INST')

def test_flipped_source_refused(tmp_path):
    b = bytearray(open(SRC, 'rb').read()); b[len(b) // 3] ^= 0x40
    bad = tmp_path / 'bad.rvt'; bad.write_bytes(b)
    r = subprocess.run([sys.executable, os.path.join(os.path.dirname(__file__), '..', 'tools', 'rvt_linkadd_clone.py'), '--inst', INST, str(bad), str(tmp_path / 'o.rvt')], capture_output=True, text=True)
    assert r.returncode != 0 and 'already damaged' in (r.stdout + r.stderr) and not (tmp_path / 'o.rvt').exists()

def test_existing_output_not_overwritten(tmp_path):
    o = tmp_path / 'o.rvt'; o.write_bytes(b'keep me')
    r = subprocess.run([sys.executable, os.path.join(os.path.dirname(__file__), '..', 'tools', 'rvt_linkadd_clone.py'), '--inst', INST, SRC, str(o)], capture_output=True, text=True)
    assert r.returncode != 0 and 'output exists' in (r.stdout + r.stderr) and o.read_bytes() == b'keep me'
