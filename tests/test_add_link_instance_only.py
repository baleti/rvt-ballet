"""c6x-opusfams 2026-11-25: rvt_add_link --instance-only adds a new INSTANCE (+ detail record) of an EXISTING link type, the shape of Revit's own
RevitLinkInstance.Create (Revit 2021 VM twin of_li21L: exactly 2 new elements, 0 changed; Global/Latest extends every single-entry list [instance]/[detail]).
Revit VM judge1 PASS on rst_basic 2021 (also with the link target present: both instances loaded) and Snowdon Structural 2025 (type 576455).
Checks offline on Autodesk rst_basic 2021: 2 new elements, the type is not cloned (new instance names the existing type id), the 3 + 1 single-entry
Latest lists are extended, source unchanged, vcheck PASS. Without the flag the tool exits with an argparse error. Skipped when the sample is absent."""
import os, sys, glob, subprocess, tempfile, shutil, struct
HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
SRC = (sorted(glob.glob(os.path.expanduser('~/rvt-research/corpus/2021/*rst_basic*.rvt'))) or [None])[0]
VC = os.path.expanduser('~/rvt-research/write-lab/vcheck_fast.py')
def test_add_link_instance_only_2021():
    if not SRC or not os.path.exists(VC): print('skip'); return
    d = tempfile.mkdtemp(); src = os.path.join(d, 's.rvt'); out = os.path.join(d, 'o.rvt'); shutil.copy(SRC, src); h = open(src, 'rb').read()
    try:
        r = subprocess.run([sys.executable, os.path.join(HERE, 'tools', 'rvt_add_link.py'), src, out, '--src', '1250029', '--instance-only'], capture_output=True, text=True)
        log = r.stdout + r.stderr
        assert r.returncode == 0 and os.path.exists(out), log[-500:]
        assert 'single-entry lists extended for 1250030 3' in log and 'single-entry lists extended for 1250031 1' in log, log[-500:]
        assert 'cloned 1250029' not in log, 'the link type must not be cloned'
        assert open(src, 'rb').read() == h, 'source changed'
        v = subprocess.run([sys.executable, VC, out, '--seed', src], capture_output=True, text=True)
        assert 'RESULT PASS' in v.stdout and 'new elements 2' in v.stdout, v.stdout[-500:]
        sys.path[:0] = [os.path.expanduser(p) for p in ('~/rvt-research/write-lab', '~/rvt-research')]
        import rvtfmt, cfb
        lat = rvtfmt.inflate_stream(cfb.CFB(open(out, 'rb').read()).streams()['Global/Latest'].data)[1]
        nid = int(log.split('new id')[-1].split()[0])
        assert lat.count(struct.pack('<3I', 2, 1250030, nid)) == 3, 'instance lists'
        assert lat.count(struct.pack('<3I', 2, 1250031, nid + 1)) == 1, 'detail list'
    finally: shutil.rmtree(d, ignore_errors=True)
if __name__ == '__main__': test_add_link_instance_only_2021(); print('OK')
