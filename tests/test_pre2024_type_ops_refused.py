"""c4x-opusyears 119: the type ops (set_type_material, set_type_num, set_type_eid, change_type) have Revit VM evidence on 2024-2026 only. On a
Revit 2020-2023 file the edit layer can be forced past its own year check (RVTBALLET_*_ANY_YEAR, research), but the product SAVE AS must still
refuse the write, with or without the pre-2024 opt-in (RVTBALLET_PRE2024_OPS=1 lists only VM-evidenced ops): no output file, source untouched.
Case: Autodesk 2020 Residential sample, panel type 83198 material -> 164957 (the same op the research run j115 saved with the gate widened
in-process). Remove an op from this test only together with VM evidence on 3 files per year."""
import os, sys, glob, shutil, tempfile, hashlib, unittest
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, R)
S = (glob.glob(os.path.expanduser('~/rvt-research/corpus/2020/*Residential*.rvt')) or [''])[0]
ENV = {'RVTBALLET_EDIT_BACKEND': 'rvtedit', 'RVTBALLET_ENABLE_TYPEEID': '1', 'RVTBALLET_TYPEMAT_ANY_YEAR': '1'}


@unittest.skipUnless(os.path.exists(S), 'Autodesk 2020 Residential sample absent')
class T(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.mkdtemp()
        self._old = {k: os.environ.get(k) for k in list(ENV) + ['RVTBALLET_PRE2024_OPS', 'SAVEGATE_JOURNAL', 'SAVEGATE_CACHE']}
        os.environ.update(ENV, SAVEGATE_JOURNAL=self.t + '/j', SAVEGATE_CACHE=self.t + '/c')
        self.src = os.path.join(self.t, 'src.rvt'); shutil.copy(S, self.src)
        self.h0 = hashlib.sha256(open(self.src, 'rb').read()).hexdigest()

    def tearDown(self):
        for k, v in self._old.items():
            if v is None: os.environ.pop(k, None)
            else: os.environ[k] = v
        shutil.rmtree(self.t, ignore_errors=True)

    def _save(self, optin):
        from rvtballet import save, edit
        if optin: os.environ['RVTBALLET_PRE2024_OPS'] = '1'
        else: os.environ.pop('RVTBALLET_PRE2024_OPS', None)
        out = os.path.join(self.t, 'out%d.rvt' % optin); ss = save.SaveSessions()
        if not ss.available: self.skipTest('savegate not available')
        try:
            save.add_edit(ss, 'm', self.src, edit.validate_op({'op': 'set_type_material', 'eid': 83198, 'target': 164957}))
            save.save_as(ss, 'm', self.src, out); res = 'ACCEPTED'
        except Exception as x: res = 'REFUSED ' + str(x)
        finally: [d.close() for d in ss.docs.values()]
        self.assertFalse(os.path.exists(out), 'a refused 2020 type edit must not leave an output file')
        self.assertEqual(hashlib.sha256(open(self.src, 'rb').read()).hexdigest(), self.h0, 'source changed')
        return res

    def test_default_refused(self):
        self.assertTrue(self._save(False).startswith('REFUSED'))

    def test_optin_still_refused(self):
        self.assertTrue(self._save(True).startswith('REFUSED'))


if __name__ == '__main__': unittest.main()
