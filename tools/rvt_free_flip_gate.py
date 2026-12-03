"""Free-space flip check of the save gate: flip bit 7 of the first, a middle and the last byte of every FREE sector (FAT entry 0xFFFFFFFF inside the file) and of every UNUSED directory entry (object type 0; bytes 0, 64, 66, 127 of the 128-byte entry), hand each to the gate as writer output with an empty manifest. Accepted = PADDING_ONLY candidate (classify: no reader sees it) or ESCAPE. usage: tools/rvt_free_flip_gate.py FILE"""
import os, sys, tempfile, shutil, json
_T = tempfile.mkdtemp(dir=os.environ.get('TMPDIR')); os.environ['SAVEGATE_JOURNAL'] = _T + '/j'; os.environ['SAVEGATE_CACHE'] = _T + '/c'; os.environ['RVTBALLET_SNAPSHOT_CACHE'] = _T + '/snap'
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')); sys.path.insert(0, os.path.expanduser('~/rvt-research/write-lab'))
from rvtballet import save
import cfb
src = os.path.join(_T, 'src.rvt'); shutil.copy(sys.argv[1], src); b = open(src, 'rb').read()
c = cfb.CFB(b); ss = c.ss; ss_sec = lambda s: (s + 1) * ss
offs = []
nfree = 0
for sec in range(len(b) // ss - 1):
    if sec < len(c.fat) and c.fat[sec] == 0xFFFFFFFF:
        nfree += 1; base = (sec + 1) * ss; offs += [('free-sector', base), ('free-sector', base + ss // 2), ('free-sector', base + ss - 1)]
s = c.header_dirstart if hasattr(c, 'header_dirstart') else None
import struct
ds = struct.unpack_from('<I', b, 48)[0]; chain = []; n = 0
while ds < 0xFFFFFFF0 and n < 100000: chain.append(ds); ds = c.fat[ds]; n += 1
for sec in chain:
    for k in range(ss // 128):
        o = (sec + 1) * ss + 128 * k
        if b[o + 66] == 0:
            for d in (0, 64, 66, 127): offs.append(('unused-dir-entry', o + d))
ss_obj = save.SaveSessions(); res = {}; acc = []
for kind, o in offs:
    y = bytearray(b); y[o] ^= 0x80; dest = os.path.join(_T, 'o.rvt')
    try: save.save_as(ss_obj, 'm', src, dest, new_bytes=bytes(y), manifest={'modified': []}); acc.append((kind, o)); os.remove(dest)
    except Exception as ex: k = type(ex).__name__; res[k] = res.get(k, 0) + 1
print('FREE SECTORS', nfree, 'CASES', len(offs), 'REFUSED', res, 'ACCEPTED', acc); shutil.rmtree(_T, ignore_errors=True)
