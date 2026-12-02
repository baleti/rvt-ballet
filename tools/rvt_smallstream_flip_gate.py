"""Flip bit 0 of bytes of the small CFB streams (BasicFileInfo, ProjectInformation) one at a time (rebuilt as a valid CFB) and hand each to the save gate.
Accepted = either a legitimately free text/unused byte or an ESCAPE (semantic corruption accepted): classify each. Usage: rvt_smallstream_flip_gate.py FILE [stride] [maxbytes]"""
import os, sys, tempfile, shutil
_T = tempfile.mkdtemp(dir=os.environ.get('TMPDIR')); os.environ['SAVEGATE_JOURNAL'] = _T + '/j'; os.environ['SAVEGATE_CACHE'] = _T + '/c'; os.environ['RVTBALLET_SNAPSHOT_CACHE'] = _T + '/snap'
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')); sys.path.insert(0, os.path.expanduser('~/rvt-research/write-lab'))
from rvtballet import save
import cfb
src = os.path.join(_T, 'src.rvt'); shutil.copy(sys.argv[1], src); ba = open(src, 'rb').read()
stride = int(sys.argv[2]) if len(sys.argv) > 2 else 1; mx = int(sys.argv[3]) if len(sys.argv) > 3 else 1 << 30
def streams(b):
    c = cfb.CFB(b); return c, {c.path(e): e for e in c.entries if e.type == 2}
def rebuild(name, data):
    c, s = streams(ba)
    for k, e in s.items(): e.data = data if k == name else c._read(e)
    o = os.path.join(_T, 'r.rvt'); cfb.write(c, o); return open(o, 'rb').read()
ss = save.SaveSessions(); c0, s0 = streams(ba); acc = []; n = 0
for name in (os.environ.get('SMALL_STREAMS') or '/BasicFileInfo,/ProjectInformation').split(','):
    if name not in s0: print('missing', name); continue
    d = c0._read(s0[name]); print(name, len(d), 'bytes', flush=True)
    for o in range(int(os.environ.get('SMALL_OFFSET', 0)), min(len(d), mx), stride):
        y = bytearray(d); y[o] ^= 1; n += 1
        try: save.save_as(ss, 'm', src, os.path.join(_T, 'o.rvt'), new_bytes=rebuild(name, bytes(y)), manifest={'modified': []}); acc.append('%s+%d' % (name, o)); os.remove(os.path.join(_T, 'o.rvt'))
        except Exception: pass
        if n % 16 == 0: print('done', n, 'accepted so far', acc, flush=True)
print('CASES', n, 'ACCEPTED', acc); shutil.rmtree(_T, ignore_errors=True)
