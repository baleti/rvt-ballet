"""c4x-opusyears 73: a Revit twin whose transaction logged an Error-severity failure was rolled back and is not a twin (j86). Fails without twin_usable."""
import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools'))
import rvt_judge1 as J
class T(unittest.TestCase):
    def test_rolled_back_twin_unusable(self):
        self.assertFalse(J.twin_usable("WARNCOUNT 40\nFAILURE Error Can't project Analytical Model. Two or more projection planes are parallel.\nDIALOG Dialog_Revit_DocWarnDialog\nTWIN applied\nCOUNT 12570\nRESULT ok\n"))
    def test_warning_only_twin_usable(self):
        self.assertTrue(J.twin_usable("FAILURE Warning Elements overlap.\nTWIN applied\nCOUNT 5\nRESULT ok\n"))
    def test_not_applied(self):
        self.assertFalse(J.twin_usable("RESULT ok\n")); self.assertFalse(J.twin_usable(None))
if __name__ == '__main__': unittest.main()
