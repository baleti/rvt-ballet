"""Pre-2024 hosted door ADD (tools/rvt_add_clone.py, clone of door 975217 moved 3 ft in x) on the Autodesk rst_basic
2020 and 2022 samples rebuilds BYTE-IDENTICAL to the outputs that passed the offline Revit VM judge (judge1, c3x-opusjudge rj4,
2026-11-22: open clean in Revit 2020 / 2022, door present at (8.184885, -37.570846, 0) exact, only allowed ids differ).
Re-pinned 2026-11-28 (c3x-opusjudge): the clone now also shifts the header outline + zone item (stale template bbox, VM strict ADD twin
FAIL before); the new bytes passed judge1 strict + bbox in Revit 2022 (and 2020, twin-flap rule).
Any writer change that alters these bytes must be re-judged in the VM before the pinned hash is updated.
Also checks: the source stays byte-identical, and Global/Latest content grows by exactly one 4-byte id (the new id is
registered, so the 2020 'unchanged Latest re-stored' CorruptModel trigger does not apply). Autodesk samples only."""
import hashlib, os, struct, subprocess, sys, tempfile, unittest
C = os.path.expanduser('~/rvt-research/corpus')
TOOL = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools', 'rvt_add_clone.py')
CASES = {   # year: (sample, new id, sha256 of the VM-passed output)
    2020: ('2020/18_rst_basic_sample_project.rvt', 1474096, 'de8bd9f4b19922a3ed07534dbd3fb79918e4a062c64f9ae406d2204b166286de'),
    2022: ('2022/30_rst_basic_sample_project.rvt', 1474603, 'a6696d9649ad2062eec813f0a925951b7b10ba970f976943331f98b42ecc2ac1'),
}

def _sha(p):
    return hashlib.sha256(open(p, 'rb').read()).hexdigest()

def _latest(p):
    sys.path[:0] = [os.path.expanduser('~/rvt-research/write-lab')]
    import cfb, rvtw
    P = rvtw.Stream(bytes(cfb.CFB(open(p, 'rb').read()).streams()['Global/Latest'].data)).payload
    return rvtw.read_member(P, P.find(rvtw.GZ))[0]

class DoorAddPinned(unittest.TestCase):
    def _run(self, year):
        rel, nid, want = CASES[year]; src = os.path.join(C, rel)
        if not os.path.exists(src): self.skipTest('no corpus')
        before = _sha(src)
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, 'o.rvt')
            r = subprocess.run([sys.executable, TOOL, src, out, '--src', '975217', '--dx', '3', '--dy', '0'], capture_output=True, text=True, timeout=1200)
            self.assertEqual(r.returncode, 0, r.stdout[-400:] + r.stderr[-400:])
            self.assertIn('new id %d' % nid, r.stdout)
            self.assertEqual(_sha(out), want, 'output differs from the VM-passed bytes: re-judge in Revit %d before updating the pin' % year)
            a, b = _latest(src), _latest(out)
            self.assertEqual(len(b), len(a) + 4)
            self.assertEqual(b.count(struct.pack('<I', nid)), a.count(struct.pack('<I', nid)) + 1)
            self.assertEqual(os.listdir(d), ['o.rvt'])
        self.assertEqual(_sha(src), before)
    def test_2020(self): self._run(2020)
    def test_2022(self): self._run(2022)

if __name__ == '__main__': unittest.main()
