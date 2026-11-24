"""c4x-opusyears 64: a work-plane-based Specialty Equipment instance (Autodesk Commercial 2020, 204606) names a SketchPlane as host. Default: delete refused with the
hosted reason, file untouched. RVTBALLET_DELETE_SKETCHPLANE_HOSTED=1 (research, until a Revit VM twin shows what Revit does with the plane) lifts only that reason."""
import os, sys, glob, unittest
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, R)
S = (glob.glob(os.path.expanduser('~/rvt-research/corpus/2020/*Commercial*.rvt')) or [''])[0]
@unittest.skipUnless(os.path.exists(S), 'sample absent')
class T(unittest.TestCase):
    def run_del(self, opt):
        os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_ENABLE_DELETE='1', RVTBALLET_PRE2024_OPS='1', RVTBALLET_DELETE_YEAR_ANY='1')
        if opt: os.environ['RVTBALLET_DELETE_SKETCHPLANE_HOSTED'] = '1'
        else: os.environ.pop('RVTBALLET_DELETE_SKETCHPLANE_HOSTED', None)
        from rvtballet import edit
        buf = open(S, 'rb').read()
        try: edit.apply_full(buf, [edit.validate_op({'op': 'delete', 'eid': 204606})]); return ''
        except Exception as x: return str(x)
    def test_default_refused(self):
        self.assertIn('hosted in a SketchPlane', self.run_del(False))
    def test_optin_lifts_only_the_sketchplane_reason(self):
        self.assertNotIn('hosted in a SketchPlane', self.run_del(True))
if __name__ == '__main__': unittest.main()
