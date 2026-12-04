"""tools/rvt_add_newlayer.py (LAB, c2x-opusadds 2026-12-04): element ADD in Revit's incremental-save layout (one new partition with the new
records + superseding copies, rows re-pointed to the new episode). Fast: refusals write nothing. Slow (RVT_SLOW=1, local twin outputs): the
tool reproduces the q119 build that the Revit VM read back identical to Revit's own in-place save of the same viewport add (Facades 2025);
only the per-save GUID/time streams may differ."""
import os, sys, subprocess, tempfile, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL = os.path.join(ROOT, 'tools', 'rvt_add_newlayer.py')
FA25 = os.path.expanduser('~/rvt-research/corpus/2025/52_Snowdon_Towers_Sample_Facades.rvt')
X119 = os.path.expanduser('~/c2x-diff/c2xq119/after.rvt'); Q119 = os.path.expanduser('~/c2x-opusadds-work/q119/q119a.rvt')
STUB = os.path.expanduser('~/c5x-opus/abl74/seed25.rvt')

def run(*a):
    return subprocess.run([sys.executable, TOOL] + list(a), capture_output=True, text=True, env=dict(os.environ, RVT_CORE_NOCACHE='1'))

class T(unittest.TestCase):
    @unittest.skipUnless(os.path.exists(FA25) and os.path.exists(STUB), 'Autodesk Facades 2025 sample / stub not present')
    def test_refuses_without_new_partition(self):
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, 'o.rvt')
            r = run(FA25, STUB, STUB + '.absent', out)      # X = an unrelated 2025 file: its partitions are not BASE's plus one
            self.assertEqual(r.returncode, 2, r.stderr); self.assertIn('not BASE plus one new partition', r.stderr); self.assertFalse(os.path.exists(out))

    @unittest.skipUnless(os.environ.get('RVT_SLOW') and all(map(os.path.exists, (FA25, X119, Q119, STUB))), 'slow (~5 min) and needs the local q119 twin + build')
    def test_reproduces_vm_pass_build(self):
        sys.path.insert(0, os.path.expanduser('~/rvt-research/write-lab')); import cfb
        with tempfile.TemporaryDirectory(dir=os.path.dirname(Q119)) as d:
            out = os.path.join(d, 'nl.rvt'); r = run(FA25, X119, STUB, out)
            self.assertEqual(r.returncode, 0, r.stderr[-500:])
            a = cfb.CFB(open(out, 'rb').read()).streams(); b = cfb.CFB(open(Q119, 'rb').read()).streams()
            self.assertEqual(sorted(a), sorted(b))
            diff = sorted(n for n in a if bytes(a[n].data) != bytes(b[n].data))
            self.assertEqual(diff, ['BasicFileInfo', 'Global/DocumentIncrementTable', 'Global/History'])

if __name__ == '__main__': unittest.main()
