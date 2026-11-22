"""c1x-rvtdel item 142: delete of the one hosted door in a Revit-made witness (tools/rvt_door_witness_vm.py, year via DOOR_BASE) is accepted by the default
gate or refused cleanly: never a half-deleted file. Skips when the witness is absent (no Autodesk sample has a door for 2025/2026). Needs ~3 GB."""
import os, subprocess, sys, tempfile, shutil, unittest, hashlib
B = os.path.expanduser(os.environ.get('DOOR_BASE', '~/c1x-door/y2025/door.rvt'))
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
@unittest.skipUnless(os.path.exists(B), 'door witness absent')
class T(unittest.TestCase):
    def test_door_delete(self):
        env = {**os.environ, 'RVTBALLET_EDIT_BACKEND': 'rvtedit', 'RVTBALLET_ENABLE_DELETE': '1'}
        q = subprocess.run([sys.executable, '-m', 'rvtballet', 'query', 'doors', B, '--tsv'], capture_output=True, text=True, cwd=R, env=env).stdout.strip().splitlines()
        self.assertEqual(len(q), 2, 'witness must hold exactly one door'); eid = q[1].split('\t')[0]
        d = tempfile.mkdtemp(); shutil.copy(B, d + '/a.rvt'); h0 = hashlib.sha256(open(d + '/a.rvt', 'rb').read()).hexdigest(); o = d + '/o.rvt'
        p = subprocess.run([sys.executable, '-m', 'rvtballet', 'edit', d + '/a.rvt', '--delete', eid, '-o', o], capture_output=True, text=True, env=env, cwd=R)
        self.assertEqual(hashlib.sha256(open(d + '/a.rvt', 'rb').read()).hexdigest(), h0, 'source must stay untouched')
        if os.path.exists(o):
            r = subprocess.run([sys.executable, '-m', 'rvtballet', 'query', 'doors', o, '--tsv'], capture_output=True, text=True, cwd=R, env=env).stdout.strip().splitlines()
            self.assertEqual(len(r), 1, 'door must be gone from the output')
        else: self.assertTrue((p.stdout + p.stderr).strip(), 'a refusal must say why')
        shutil.rmtree(d, ignore_errors=True)
if __name__ == '__main__': unittest.main()
