"""Flip bit 0 of EVERY byte of the CFB header (0..511) and of the first 4 directory entries (512 bytes), one at a time, and hand each to the save gate.
Prints the ACCEPTED offsets (each is either a legitimately unused field or an ESCAPE to investigate). Usage: rvt_header_flip_gate.py FILE [bit-mask]"""
import os, sys, tempfile, shutil, struct, signal
_T = tempfile.mkdtemp(dir=os.environ.get('TMPDIR')); os.environ['SAVEGATE_JOURNAL'] = _T + '/j'; os.environ['SAVEGATE_CACHE'] = _T + '/c'; os.environ['RVTBALLET_SNAPSHOT_CACHE'] = _T + '/snap'
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from rvtballet import save
src = os.path.join(_T, 'src.rvt'); shutil.copy(sys.argv[1], src); b = open(src, 'rb').read(); x = int(sys.argv[2], 0) if len(sys.argv) > 2 else 1
ssz = 1 << struct.unpack_from('<H', b, 30)[0]; d0 = (struct.unpack_from('<I', b, 48)[0] + 1) * ssz
offs = [('hdr', o) for o in range(512 if not os.environ.get('HDR_DIRSTART') else 0)] + [('dir', d0 + o) for o in range(int(os.environ.get('HDR_DIRSTART', 0)), int(os.environ.get('HDR_DIRSPAN', 512)))]
_tg = os.environ.get('HDR_TARGET')
if _tg:  # 'fat' = first FAT sector entries (one byte per HDR_STRIDE), 'minifat' = first HDR_SPAN bytes of the mini-FAT start sector
    _st = int(os.environ.get('HDR_STRIDE', 1)); _sp = int(os.environ.get('HDR_SPAN', 512))
    _sec = struct.unpack_from('<I', b, 76 + 4 * int(os.environ.get('HDR_FATIDX', 0)))[0] if _tg == 'fat' else struct.unpack_from('<I', b, 60)[0]
    offs = [(_tg, (_sec + 1) * ssz + o) for o in range(0, min(_sp, ssz), _st)]
ss = save.SaveSessions(); acc = []
def _t(*a): raise TimeoutError
signal.signal(signal.SIGALRM, _t)
for k, (w, o) in enumerate(offs):
    y = bytearray(b); y[o] ^= x; dest = os.path.join(_T, 'o.rvt'); signal.alarm(120)
    try: save.save_as(ss, 'm', src, dest, new_bytes=bytes(y), manifest={'modified': []}); acc.append('%s+%d' % (w, o - (d0 if w == 'dir' else (offs[0][1] if w in ('fat', 'minifat') else 0)))); os.remove(dest)
    except Exception: pass
    signal.alarm(0)
    if k % 128 == 127: print('done', k + 1, 'accepted so far', acc, flush=True)
print('ACCEPTED', acc); shutil.rmtree(_T, ignore_errors=True)
