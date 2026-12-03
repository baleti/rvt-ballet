"""RvtAdapter._empty_members: a changed partition with a member that inflates to 0 bytes is Revit CorruptModel (VM c2x-q62j: delete of a
writer-added floor on the Autodesk Snowdon Structural 2025 sample left an empty member; rvt-ballet refused it, savegate did not).
The legitimate drop-members delete (q81, VM PASS) has no empty member and must stay clean. Local outputs only, skipped when absent."""
import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
W = os.path.expanduser('~/c2x-opusadds-work/')
BAD = (W + 'ff25p/prodfit25.rvt', W + 'q62/dlfl.rvt')
GOOD = (os.path.expanduser('~/c4x-opusadds-work/q126/one.rvt'), W + 'q81/dlt.rvt')

def _rd(p): return open(p, 'rb').read()

class T(unittest.TestCase):
    @unittest.skipUnless(all(map(os.path.exists, BAD + GOOD)), 'local outputs absent')
    def test_empty_member_flagged_dropped_member_clean(self):
        from savegate.adapters import RvtAdapter
        a = RvtAdapter()
        bad = a._empty_members([_rd(p) for p in BAD])
        self.assertTrue(bad and bad[0][0] == 'empty_member', bad)
        self.assertEqual(a._empty_members([_rd(p) for p in GOOD]), [])
        self.assertEqual(a._empty_members([_rd(BAD[0]), _rd(BAD[0])]), [])      # unchanged file: nothing to report

if __name__ == '__main__': unittest.main()
