"""rvt_add_clone fails closed when the output splits the partition's first gzip member (layout Revit 2024 rejected with CorruptModelException twice).
HVAC 2024 sample + forced edit engine -> REFUSED, output removed. Needs $RVT_CORPUS (default ~/rvt-research/corpus); ~1.5 min."""
import os, sys, glob, subprocess, tempfile, unittest
CORPUS = os.environ.get('RVT_CORPUS', os.path.expanduser('~/rvt-research/corpus'))
TOOL = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools', 'rvt_add_clone.py')

class LayoutGuard(unittest.TestCase):
    def _split(self, extra):
        f = glob.glob(CORPUS + '/2024/42_Snowdon_Towers_Sample_HVAC.rvt')
        if not f: self.skipTest('no corpus')
        d = tempfile.mkdtemp(); out = os.path.join(d, 'o.rvt')
        env = dict(os.environ, RVT_ADD_EDITENGINE='1', RVT_ADD_EDITENGINE_FORCE='1', HDR_SKIP='1', REC_SKIP='1', ITEM_SKIP='1', **extra)
        for k in ('RVT_ADD_LAYOUT_FORCE',) + (() if 'RVT_ADD_SPLIT_STRICT' in extra else ('RVT_ADD_SPLIT_STRICT',)): env.pop(k, None)
        r = subprocess.run([sys.executable, TOOL, f[0], out, '--src', '1365188'], capture_output=True, text=True, env=env)
        return r, out

    def test_split_first_member_kept_when_frames_consistent(self):
        """c5x-opusdiag 2026-11-22: the split layout with rule-based frames opens clean in Revit (2025 Plumbing cases32, 2024 HVAC this
        exact case cases33), so it is kept when the frames agree with the payload model. Fails with the old unconditional refusal."""
        r, out = self._split({})
        self.assertEqual(r.returncode, 0, r.stdout[-400:] + r.stderr[-400:]); self.assertIn('frames consistent with the model: kept', r.stdout); self.assertTrue(os.path.exists(out))

    def test_split_first_member_refused_in_strict_mode(self):
        r, out = self._split({'RVT_ADD_SPLIT_STRICT': '1'})
        self.assertNotEqual(r.returncode, 0); self.assertIn('first member was split', r.stdout + r.stderr); self.assertFalse(os.path.exists(out))

    def test_single_partition_editengine_default_equals_writelab(self):
        """single-partition default for the edit engine is skip 0: output byte-identical to the write-lab engine (the former write-lab layout; NOTE Revit 2024 later rejected it, so the tool default is now profile B and this equality is checked with RVT_ADD_PROFILE=A). Fails with the old default skip 1 (split layout, refused)."""
        import hashlib
        f = glob.glob(CORPUS + '/2024/42_Snowdon_Towers_Sample_HVAC.rvt')
        if not f: self.skipTest('no corpus')
        with tempfile.TemporaryDirectory() as d:
            h = []
            for k, extra in enumerate(({}, {'RVT_ADD_EDITENGINE': '1'})):
                out = os.path.join(d, 'o%d.rvt' % k); env = dict(os.environ, RVT_ADD_PROFILE='A', **extra)
                for _k in ('HDR_SKIP', 'REC_SKIP', 'ITEM_SKIP', 'RVT_ADD_LAYOUT_FORCE'): env.pop(_k, None)
                r = subprocess.run([sys.executable, TOOL, f[0], out, '--src', '1365188'], capture_output=True, text=True, env=env)
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr); h.append(hashlib.sha1(open(out, 'rb').read()).hexdigest())
            self.assertEqual(h[0], h[1])
if __name__ == '__main__': unittest.main()
