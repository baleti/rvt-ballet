"""c3x-opusjudge 2026-11-28: a cloned FamilyInstance must carry its OWN cached outline. rvt_add_clone moved only the record's origin fields
(FamilyInstance.m_instOrigin, Trf.m_or); the element header's Outline.m_minmax and the zone item's cached box kept the template's coordinates.
VM proof (strict ADD twin, judge1 f8d9848): door 975217 cloned +3 ft x on the Autodesk rst_basic 2020 / 2022 samples opened clean with the
exact Location, but Revit's bbox stayed at the template (x 5.18) while Revit's own CopyElement of the template has it at 8.18.
Checks: no double of the template x remains in the clone's header / item / record, and the new x appears in all three. Autodesk samples only."""
import os, struct, subprocess, sys, tempfile, unittest
C = os.path.expanduser('~/rvt-research/corpus')
TOOL = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools', 'rvt_add_clone.py')
CASES = {2020: ('2020/18_rst_basic_sample_project.rvt', 1474096), 2022: ('2022/30_rst_basic_sample_project.rvt', 1474603)}
X0 = 5.18488466282929

def _hits(path, eid, x):
    sys.path[:0] = [os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research')]
    os.environ['RVT_GEOM'] = '1'
    import rvtgen
    T = rvtgen.Gen(path).template(eid); out = {}
    for part in ('hdr', 'rec', 'item'):
        b = T[part]; out[part] = sum(1 for o in range(len(b) - 7) if abs(struct.unpack_from('<d', b, o)[0] - x) < 1e-6)
    return out

class OutlineShifted(unittest.TestCase):
    def _run(self, year):
        rel, nid = CASES[year]; src = os.path.join(C, rel)
        if not os.path.exists(src): self.skipTest('no corpus')
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, 'o.rvt')
            r = subprocess.run([sys.executable, TOOL, src, out, '--src', '975217', '--dx', '3', '--dy', '0'], capture_output=True, text=True, env=dict(os.environ, RVT_CORE_NOCACHE='1'))
            self.assertEqual(r.returncode, 0, r.stdout[-400:] + r.stderr[-400:])
            old, new = _hits(out, nid, X0), _hits(out, nid, X0 + 3.0)
            self.assertEqual(old, {'hdr': 0, 'rec': 0, 'item': 0}, 'template x left in the clone: %r' % old)
            self.assertTrue(all(new[k] > 0 for k in ('hdr', 'rec', 'item')), new)
    def test_gate_refuses_stale_outline(self):
        rel, nid = CASES[2022]; src = os.path.join(C, rel)
        if not os.path.exists(src): self.skipTest('no corpus')
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, 'o.rvt')
            r = subprocess.run([sys.executable, TOOL, src, out, '--src', '975217', '--dx', '3', '--dy', '0'], capture_output=True, text=True, env=dict(os.environ, RVT_CORE_NOCACHE='1', RVT_ADD_CLONE_SHIFT_OUTLINE='0'))
            self.assertNotEqual(r.returncode, 0); self.assertIn('does not contain their origin', r.stdout + r.stderr); self.assertEqual(os.listdir(d), [])
    def test_2020(self): self._run(2020)
    def test_2022(self): self._run(2022)

if __name__ == '__main__': unittest.main()
