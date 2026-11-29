"""c4x-opusyears 70 (regression, Revit-proven): rotating structural column 1436414 by 90 deg on the 2021 rst_basic sample MUST stay refused, file untouched.
Our raw rotate changes only the column record, and the reader (and Revit, on opening it) then derives a new 'Cross-Section Rotation' for the column's
AnalyticalModelColumn 1436415. Revit VM j86 (2021 and 2022): the Revit-made twin of the SAME rotate fails with Error 'Can't project Analytical Model. Two or
more projection planes are parallel.' and Revit rolls it back. So the output would be a state Revit itself refuses to create; the gate's
'changed el:1436415' refusal is correct and no echo rule may whitelist it."""
import os, sys, glob, shutil, tempfile, unittest
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, R)
S = (glob.glob(os.path.expanduser('~/rvt-research/corpus/2021/*rst_basic*.rvt')) or [''])[0]

@unittest.skipUnless(os.path.exists(S), 'sample absent')
class T(unittest.TestCase):
    def test_column_rotate_refused(self):
        d = tempfile.mkdtemp(prefix='rotecho-')
        try:
            os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_PRE2024_OPS='1', SAVEGATE_JOURNAL=d + '/jr', SAVEGATE_CACHE=d + '/ca')
            from rvtballet import save, edit
            for o in list(save.PRE2024_OPS): save.PRE2024_OPS[o] = set(save.PRE2024_OPS[o]) | {'rotate'}      # rotate is research on 2020-2023 (not in the default op table)
            src = d + '/src.rvt'; out = d + '/out.rvt'; shutil.copy(S, src); before = open(src, 'rb').read()
            ss = save.SaveSessions()
            # either refusal is correct: the edit layer now refuses first ('attached ... AnalyticalModelColumn 1436415'), the gate ('changed el:1436415') stays behind it
            with self.assertRaises(Exception) as cm:
                save.add_edit(ss, 'r', src, edit.validate_op({'op': 'rotate', 'eid': 1436414, 'deg': 90}))
                save.save_as(ss, 'r', src, out)
            self.assertIn('1436415', str(cm.exception))
            self.assertFalse(os.path.exists(out))
            self.assertEqual(open(src, 'rb').read(), before)
        finally: shutil.rmtree(d, ignore_errors=True)

if __name__ == '__main__': unittest.main()
