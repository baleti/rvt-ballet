"""c4x-rvtdiff 144 originally: the product path accepted a move of window 301612 (4 nested sub-components, house3 synthetic scene) with 0 unexpected
gate differences. Since queue 66 a hosted insert moved alone is refused (host SWall 301602 opening would go stale), so this now asserts the
refusal is clean on the rvtedit backend: host named, no output written, source copy bytes unchanged."""
import os, subprocess, sys, tempfile, shutil, unittest, hashlib
S = os.path.expanduser('~/rvt-research/write-lab/scenes/2024_house3.rte')
@unittest.skipUnless(os.path.exists(S), 'scene absent')
class T(unittest.TestCase):
    def test_window_assembly_hosted_refused(self):
        d = tempfile.mkdtemp(); shutil.copy(S, d + '/h.rvt'); o = d + '/o.rvt'
        p = subprocess.run([sys.executable, '-m', 'rvtballet', 'edit', d + '/h.rvt', '--move', '301612', '0.5', '0', '0', '-o', o],
                           capture_output=True, text=True, env={**os.environ, 'RVTBALLET_EDIT_BACKEND': 'rvtedit'}, cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        before = hashlib.sha256(open(S, 'rb').read()).hexdigest()
        self.assertIn('hosted by SWall 301602', p.stdout + p.stderr)
        self.assertFalse(os.path.exists(o), 'refused move wrote an output')
        self.assertEqual(hashlib.sha256(open(d + '/h.rvt', 'rb').read()).hexdigest(), before)
        shutil.rmtree(d, ignore_errors=True)
if __name__ == '__main__': unittest.main()
