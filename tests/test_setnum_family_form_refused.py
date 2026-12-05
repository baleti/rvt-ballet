"""set_num on a family form (ExtrusionElem) used to be accepted: Autodesk 2026 sample family, Extrusion 82 'Extrusion End' 1.4993 -> 1.6 saved
and opened clean with readback 1.6, but the stored solid stays at the old end and Revit's own twin of the same edit fails 'Constraints are not
satisfied' (locked labelled dimensions 442/472, ref plane 47): a semantically wrong file accepted (c3x-opusjudge 269). Must be refused, file
untouched. Fails without FAMILY_FORM_CLASSES in rvtballet/edit.py _set_num_by_pid."""
import os,subprocess,tempfile,unittest,hashlib,shutil,glob
F=os.path.expanduser('~/rvt-samples/racbasicsamplefamily-2026.rfa')
@unittest.skipUnless(os.path.exists(F),'2026 sample family absent')
class T(unittest.TestCase):
    def test_extrusion_end_refused(self):
        d=tempfile.mkdtemp(); s=os.path.join(d,'s.rfa'); shutil.copy(F,s); h=hashlib.sha256(open(s,'rb').read()).hexdigest(); o=os.path.join(d,'o.rfa')
        p=subprocess.run(['rvt-ballet','edit',s,'--set-num','82','Extrusion End','1.6','-o',o],capture_output=True,text=True,env={**os.environ,'RVTBALLET_EDIT_BACKEND':'rvtedit','RVT_CORE_NOCACHE':'1'})
        self.assertFalse(os.path.exists(o),(p.stdout+p.stderr)[-400:]); self.assertIn('family form',p.stdout+p.stderr)
        self.assertEqual(h,hashlib.sha256(open(s,'rb').read()).hexdigest())
if __name__=='__main__': unittest.main()
