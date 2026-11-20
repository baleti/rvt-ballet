"""c2x-rvtwrite2: Revit 2017/2018 project (Autodesk samples) must be refused by SAVE AS with the precise year message, source untouched, no output file created. 2016 has no local sample (not measured)."""
import os, sys, tempfile, shutil, hashlib
_T = tempfile.mkdtemp(); os.environ.update(SAVEGATE_JOURNAL=_T+'/j', SAVEGATE_CACHE=_T+'/c', RVTBALLET_SNAPSHOT_CACHE=_T+'/snap', RVTBALLET_EDIT_BACKEND='rvtedit')
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
for p in (os.path.expanduser('~/rvt-research'), os.path.expanduser('~/src/savegate')): sys.path.insert(0, p)
from rvtballet import save
if not save.SaveSessions().available: print('skip'); sys.exit(0)
try:
    n = 0
    for y in (2017, 2018):
        dd = os.path.expanduser('~/rvt-research/corpus/%d' % y)
        fs = sorted(f for f in os.listdir(dd) if f.endswith('.rvt')) if os.path.isdir(dd) else []
        if not fs: print('no file', y); continue
        src = os.path.join(_T, 's%d.rvt' % y); out = os.path.join(_T, 'o%d.rvt' % y)
        shutil.copy(os.path.join(dd, fs[0]), src); h0 = hashlib.sha256(open(src, 'rb').read()).hexdigest()
        try:
            ss = save.SaveSessions(); ss.doc('m', src); save.save_as(ss, 'm', src, out, overwrite=True); raise SystemExit('ESCAPE: %d saved' % y)
        except SystemExit: raise
        except BaseException as e:
            assert type(e).__name__ == 'UnsupportedVersion' and 'cannot be saved' in str(e) and 'writable years' in str(e), (y, type(e).__name__, str(e)[:200])
        assert not os.path.exists(out) and hashlib.sha256(open(src, 'rb').read()).hexdigest() == h0
        n += 1
    print('OK year-gate 2017/2018 refusals', n)
finally: shutil.rmtree(_T, ignore_errors=True)
