"""rvt_core.joined must not accept a gzip member whose trailer (CRC32/ISIZE) is wrong: it returns None so the Python path (zlib) decides.
Regression for the native-vs-Python difference on a bit-flipped Autodesk sample (c3x-c4x-native item 33). Autodesk sample only.
Run: python3 tests/test_joined_damaged_member.py"""
import os, sys, glob, struct, zlib
here = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, here)
try: import rvt_core
except ImportError: print('SKIP no rvt_core'); sys.exit(0)
import olefile
from rvtfmt import strip_pages, GZ, PAGE_PAYLOAD
f = sorted(glob.glob(os.path.join(here, 'samples', '*.RVT')) + glob.glob(os.path.join(here, 'samples', '*.rvt')))
if not f: print('SKIP no sample'); sys.exit(0)
o = olefile.OleFileIO(f[0]); done = False
for e in o.listdir(streams=True):
    pn = '/'.join(e)
    if not pn.startswith('Partitions/'): continue
    raw = bytearray(o.openstream(pn).read())
    if rvt_core.joined(bytes(raw)) is None: continue
    data = strip_pages(bytes(raw)); i = data.find(GZ)
    if i < 24: continue
    size = struct.unpack_from('<I', data, i - 16)[0]; end = i + size - 8
    body = data[i + 10:end]; d = zlib.decompressobj(-15); d.decompress(body); tpos = end - len(d.unused_data)
    if tpos + 4 >= PAGE_PAYLOAD: continue            # trailer must sit in the first page so stored offset == stripped offset
    raw[tpos] ^= 1                                    # CRC32 bit flip, inflate itself still succeeds
    assert rvt_core.joined(bytes(raw)) is None, 'native joined accepted a member with a wrong CRC'
    done = True; break
print('PASS' if done else 'SKIP (no suitable member)')
