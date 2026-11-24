"""c4x-opusyears: Revit 2019 project (Autodesk rst_basic sample, 4-byte ids like 2020-2023 but NOT in the per-year op table) must be refused by
SAVE AS, also with the pre-2024 research opt-in (RVTBALLET_PRE2024_OPS=1 lists 2020-2023 only): no output file, source untouched.
Complements tests/test_save_year_gate_2016_2018.py (2017/2018). Fails if 2019 ever becomes writable without its own VM evidence."""
import os, sys, glob, tempfile, shutil, hashlib, unittest
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, R)
S = (glob.glob(os.path.expanduser('~/rvt-research/corpus/2019/*rst_basic*.rvt')) or [''])[0]


@unittest.skipUnless(os.path.exists(S), 'Autodesk 2019 sample absent')
class T(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.mkdtemp()
        self._old = {k: os.environ.get(k) for k in ('RVTBALLET_PRE2024_OPS', 'SAVEGATE_JOURNAL', 'SAVEGATE_CACHE', 'RVTBALLET_EDIT_BACKEND')}
        os.environ.update(SAVEGATE_JOURNAL=self.t + '/j', SAVEGATE_CACHE=self.t + '/c', RVTBALLET_EDIT_BACKEND='rvtedit')
        self.src = os.path.join(self.t, 'src.rvt'); shutil.copy(S, self.src)
        self.h0 = hashlib.sha256(open(self.src, 'rb').read()).hexdigest()

    def tearDown(self):
        for k, v in self._old.items():
            if v is None: os.environ.pop(k, None)
            else: os.environ[k] = v
        shutil.rmtree(self.t, ignore_errors=True)

    def _save(self, optin):
        from rvtballet import save
        if optin: os.environ['RVTBALLET_PRE2024_OPS'] = '1'
        else: os.environ.pop('RVTBALLET_PRE2024_OPS', None)
        out = os.path.join(self.t, 'out%d.rvt' % optin); ss = save.SaveSessions()
        if not ss.available: self.skipTest('savegate not available')
        try: ss.doc('m', self.src); save.save_as(ss, 'm', self.src, out, overwrite=True); res = 'ACCEPTED'
        except Exception as x: res = 'REFUSED %s %s' % (type(x).__name__, x)
        finally: [d.close() for d in ss.docs.values()]
        self.assertFalse(os.path.exists(out), 'a 2019 save must not leave an output file')
        self.assertEqual(hashlib.sha256(open(self.src, 'rb').read()).hexdigest(), self.h0, 'source changed')
        return res

    def test_default_refused(self):
        self.assertIn('UnsupportedVersion Revit 2019 file cannot be saved', self._save(False))

    def test_optin_refused(self):
        self.assertIn('UnsupportedVersion Revit 2019 file cannot be saved', self._save(True))


if __name__ == '__main__': unittest.main()
