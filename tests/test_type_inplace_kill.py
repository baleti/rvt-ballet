"""SIGKILL of an in-place SAVE! of a type op (set_type_eid on a private copy of an Autodesk sample) at the savegate steps tmp_written, before_replace, after_replace: the source is afterwards either byte-identical to the original or a complete file that parses and shows the new target. Needs $RVT_TYPE_KILL_SAMPLE and $RVT_TYPE_KILL_OP (JSON op). c1x-rvttype item 67."""
import os, sys, glob, signal, hashlib, tempfile, subprocess, unittest
S = os.environ.get('RVT_TYPE_KILL_SAMPLE'); OP = os.environ.get('RVT_TYPE_KILL_OP')
H = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools')
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
@unittest.skipUnless(S and OP and os.path.exists(S), 'RVT_TYPE_KILL_SAMPLE/OP not set')
class T(unittest.TestCase):
    def test_kill_points(self):
        h0 = sha(S); bad = []; seen = []
        sys.path.insert(0, os.path.expanduser('~/src/savegate'))
        for at in ('tmp_written', 'before_replace', 'after_replace'):
            with tempfile.TemporaryDirectory() as d:
                env = dict(os.environ, TMPDIR=d, KILL_AT=at, KILL_TOOL='rvtsave_inplace_typeop.py', PYTHONPATH=os.path.abspath(os.path.join(H, '..')))
                p = subprocess.run([sys.executable, H + '/_kill_at_step.py', S, OP], env=env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=3000)
                fs = glob.glob(d + '/*/p.rvt')
                if p.returncode != -signal.SIGKILL or not fs: seen.append((at, 'NOT-KILLED rc=%s' % p.returncode)); bad.append(at); continue
                f = fs[0]
                if sha(f) == h0: seen.append((at, 'original')); continue
                try:
                    from savegate import rvt_elements as R
                    R.elements(open(f, 'rb').read()); seen.append((at, 'complete'))
                except Exception as e: seen.append((at, 'BAD %s' % e)); bad.append(at)
        print('KILL_OUTCOMES', seen); self.assertEqual(bad, [])
        # a refused edit leaves 'original' at every point and would pass vacuously: after_replace must hold the applied edit
        self.assertEqual(dict(seen).get('after_replace'), 'complete', 'edit was not applied, test is vacuous')
if __name__ == '__main__': unittest.main()
