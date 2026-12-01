"""c1x-rvtlink 2026-12-01: rvt_add_link --instance-only on top of a REVIT-MADE link add (2025 Autodesk HVAC sample, pair lx25 from the Revit VM, opt-in
via env RVTB_LX25_ADDED=<path to the Revit-made 'added' file>). Revit 2025 VM judge: output opens clean, all 3 instances (old, Revit-made, ours) read back loaded.
Offline checks: builds, source unchanged, new id above the Revit-made one, output passes save.source_damage. Skipped when the file is absent."""
import os, sys, subprocess, tempfile, shutil
HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
SRC = os.environ.get('RVTB_LX25_ADDED') or os.path.expanduser('~/c5x-link/fl/lx25_added.rvt')
def test_chain_on_revit_made_add_2025():
    if not os.path.exists(SRC): print('skip'); return
    sys.path.insert(0, HERE)
    from rvtballet import save
    d = tempfile.mkdtemp(); src = os.path.join(d, 's.rvt'); out = os.path.join(d, 'o.rvt'); shutil.copy(SRC, src); h = open(src, 'rb').read()
    try:
        r = subprocess.run([sys.executable, os.path.join(HERE, 'tools', 'rvt_add_link.py'), src, out, '--src', '1362428', '--instance-only'], capture_output=True, text=True)
        log = r.stdout + r.stderr
        assert r.returncode == 0 and os.path.exists(out), log[-500:]
        assert int(log.split('new id')[-1].split()[0]) > 1544397, log[-300:]
        assert open(src, 'rb').read() == h, 'source changed'
        assert not save.source_damage(open(out, 'rb').read()), 'damaged blocks in output'
    finally: shutil.rmtree(d, ignore_errors=True)
if __name__ == '__main__': test_chain_on_revit_made_add_2025(); print('OK')
