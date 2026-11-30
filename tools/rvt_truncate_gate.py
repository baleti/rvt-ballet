"""Truncation / zero-fill check of the save gate: hand the gate FILE cut at several points (and with a 4 KiB zero-filled hole) and expect every one refused.
Accepted = ESCAPE (severity 1). Usage: rvt_truncate_gate.py FILE (use an Autodesk sample or synthetic file)."""
import os, sys, tempfile, shutil
_T = tempfile.mkdtemp(dir=os.environ.get('TMPDIR')); os.environ['SAVEGATE_JOURNAL'] = _T + '/j'; os.environ['SAVEGATE_CACHE'] = _T + '/c'; os.environ['RVTBALLET_SNAPSHOT_CACHE'] = _T + '/snap'
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from rvtballet import save
src = os.path.join(_T, 'src.rvt'); shutil.copy(sys.argv[1], src); b = open(src, 'rb').read(); n = len(b); ss = save.SaveSessions(); bad = 0
cases = [('cut-1', b[:-1]), ('cut-512', b[:-512]), ('cut-4096', b[:-4096]), ('cut50%', b[:n // 2]), ('cut-header', b[:512]), ('empty', b'')]
cases += [('zero4k@%d%%' % p, b[:int(n * p / 100) // 512 * 512] + bytes(4096) + b[int(n * p / 100) // 512 * 512 + 4096:]) for p in (5, 30, 60, 95)]
for name, y in cases:
    dest = os.path.join(_T, 'o.rvt')
    try:
        save.save_as(ss, 'm', src, dest, new_bytes=y, manifest={'modified': []}); print('ESCAPE', name); bad += 1; os.remove(dest)
    except Exception as e: print('refused', name, type(e).__name__)
print('ESCAPES', bad); shutil.rmtree(_T, ignore_errors=True); sys.exit(1 if bad else 0)
