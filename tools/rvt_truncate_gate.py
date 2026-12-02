"""Truncation / zero-fill check of the save gate: hand the gate FILE cut at several points (and with a 4 KiB zero-filled hole) and expect every one refused.
Accepted = ESCAPE (severity 1). Usage: rvt_truncate_gate.py FILE (use an Autodesk sample or synthetic file)."""
import os, sys, tempfile, shutil
_T = tempfile.mkdtemp(dir=os.environ.get('TMPDIR')); os.environ['SAVEGATE_JOURNAL'] = _T + '/j'; os.environ['SAVEGATE_CACHE'] = _T + '/c'; os.environ['RVTBALLET_SNAPSHOT_CACHE'] = _T + '/snap'
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from rvtballet import save
src = os.path.join(_T, 'src.rvt'); shutil.copy(sys.argv[1], src); b = open(src, 'rb').read(); n = len(b); ss = save.SaveSessions(); bad = 0
cases = [('cut-1', b[:-1]), ('cut-512', b[:-512]), ('cut-4096', b[:-4096]), ('cut50%', b[:n // 2]), ('cut-header', b[:512]), ('empty', b'')]
cases += [('append1', b + b'\0'), ('append512', b + bytes(512)), ('append4k', b + bytes(4096)), ('append-dup-tail4k', b + b[-4096:]), ('append-garbage', b + b'\xde\xad\xbe\xef' * 128)]      # c6x-rvtwrite 213
cases += [('zero4k@%d%%' % p, b[:int(n * p / 100) // 512 * 512] + bytes(4096) + b[int(n * p / 100) // 512 * 512 + 4096:]) for p in (5, 30, 60, 95)]
def swap(i, j, k=512):
    a, c = bytearray(b), 0
    a[i:i + k], a[j:j + k] = b[j:j + k], b[i:i + k]; return bytes(a)
def dup(i, j, k=512):
    a = bytearray(b); a[i:i + k] = b[j:j + k]; return bytes(a)
for p1, p2 in ((10, 60), (30, 90), (50, 51)):
    i, j = int(n * p1 / 100) // 512 * 512, int(n * p2 / 100) // 512 * 512
    if b[i:i + 512] != b[j:j + 512]: cases += [('swap512@%d,%d' % (p1, p2), swap(i, j)), ('swap4k@%d,%d' % (p1, p2), swap(i, j, 4096)), ('dup512@%d<-%d' % (p1, p2), dup(i, j))]
import struct
shift = struct.unpack_from('<H', b, 0x1E)[0]; ssz = 1 << shift; dir0 = struct.unpack_from('<I', b, 0x30)[0]; fat0 = struct.unpack_from('<I', b, 0x4C)[0]; mini0 = struct.unpack_from('<I', b, 0x3C)[0]
def flip(o, x=0x01):
    a = bytearray(b); a[o] ^= x; return bytes(a)
for nm, o in (('byteorder', 0x1C), ('sectorshift', 0x1E), ('nfat', 0x2C), ('dirstart', 0x30), ('cutoff', 0x38), ('minifatstart', 0x3C), ('difat0', 0x4C)): cases.append(('hdr-' + nm, flip(o)))
for k in (0, 1, 2, 3):      # directory entries 0..3: name, type, start sector, size
    base = (dir0 + 1) * ssz + k * 128
    if base + 128 <= n: cases += [('dir%d-name' % k, flip(base)), ('dir%d-start' % k, flip(base + 0x74)), ('dir%d-size' % k, flip(base + 0x78))]
fb = (fat0 + 1) * ssz
for k in (0, 1, 5, 40): cases.append(('fat[%d]' % k, flip(fb + 4 * k)))
a = bytearray(b); a[fb + 20:fb + 24], a[fb + 24:fb + 28] = b[fb + 24:fb + 28], b[fb + 20:fb + 24]
if bytes(a) != b: cases.append(('fat-swap5,6', bytes(a)))
for name, y in cases:
    dest = os.path.join(_T, 'o.rvt'); import signal, time; t0 = time.time(); signal.signal(signal.SIGALRM, lambda *a: (_ for _ in ()).throw(TimeoutError('HANG'))); signal.alarm(int(os.environ.get('CASE_TIMEOUT', '60')))
    try:
        save.save_as(ss, 'm', src, dest, new_bytes=y, manifest={'modified': []}); print('ESCAPE', name); bad += 1; os.remove(dest)
    except TimeoutError: print('HANG', name); bad += 1
    except Exception as e: print('refused', name, type(e).__name__, '%.0fs' % (time.time() - t0), flush=True)
    signal.alarm(0)
print('ESCAPES', bad); shutil.rmtree(_T, ignore_errors=True); sys.exit(1 if bad else 0)
