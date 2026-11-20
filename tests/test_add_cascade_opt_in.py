"""INS_MERGE_CASCADE: a 2023 FI ADD whose insert does not fit the first partition member is REFUSED by default (layout guard) and also with the
opt-in INS_MERGE_CASCADE=1 (now refused by the wlpart cascade guards: no oversize merged piece is ever written). NOT a Revit verdict (the Revit VM judge of the cascade layout is pending).
Needs $RVT_ADD_SAMPLE_2023 (Autodesk rst_basic 2023) and $RVT_ADD_SRC_2023 (a registered, childless FamilyInstance id, e.g. 512451)."""
import os, sys, subprocess, tempfile, unittest
S = os.environ.get('RVT_ADD_SAMPLE_2023'); SRC = os.environ.get('RVT_ADD_SRC_2023', '512451')
TOOL = os.path.join(os.path.dirname(__file__), '..', 'tools', 'rvt_add_clone.py'); sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
@unittest.skipUnless(S and os.path.exists(S), 'RVT_ADD_SAMPLE_2023 not set')
class T(unittest.TestCase):
    def test_default_and_cascade_both_refused_cleanly(self):
        from rvtballet.save import source_damage
        with tempfile.TemporaryDirectory() as d:
            o1, o2 = os.path.join(d, 'a.rvt'), os.path.join(d, 'c.rvt')
            r = subprocess.run([sys.executable, TOOL, S, o1, '--src', SRC], capture_output=True, text=True)
            self.assertNotEqual(r.returncode, 0); self.assertFalse(os.path.exists(o1))
            r = subprocess.run([sys.executable, TOOL, S, o2, '--src', SRC], capture_output=True, text=True, env=dict(os.environ, INS_MERGE_CASCADE='1'))
            # 2026-11-20 (c5x-opusdiag): the cascade guards of write-lab wlpart (11ea417, 60fa393) now refuse this 2023 add (the cascade would have to re-split member 139, one record cut mid-record by Revit, and merge it into an oversize member: the r23c CorruptModel 105 defect). The safe outcome is a clean refusal with nothing written; a Revit-accepted 2023 output exists only as the hand-split r23_fixall
            self.assertEqual(r.returncode, 2, r.stderr[-300:]); self.assertIn('nothing written', r.stderr); self.assertFalse(os.path.exists(o2))
if __name__ == '__main__': unittest.main()
