"""cfb.write across FAT/DIFAT boundaries (c3x-opusjudge 2026-11-22): the Autodesk Construction 2026 template re-expressed with 512-byte sectors
(v3) so the first/second/third DIFAT sector is needed at ~7/15/23 MB; one stream grown to land just below, on and above each FAT count
109, 236, 363; every stream must read back byte-exact with olefile and cfb. Skips without the sample or olefile. (Revit files use 4096-byte
sectors: DIFAT starts near 457 MB, which plain edits of real files never reach.)"""
# DIFAT/FAT boundary sweep of write-lab cfb.write on a 512-byte-sector (v3) copy of an Autodesk template; every stream checked with olefile + cfb
import sys, os, struct, tempfile, hashlib
sys.path.insert(0, os.path.expanduser('~/rvt-research/write-lab'))
import cfb
try: import olefile
except ImportError: print('skip: no olefile'); sys.exit(0)
SRC = os.path.expanduser('~/rvt-research/corpus/2026/77_Construction-DefaultMetric.rte')
if not os.path.exists(SRC): print('skip: no sample'); sys.exit(0)
d = tempfile.mkdtemp()
def v3(c):
    c.ss = 512; c.ssh = 9; c.major = 3; struct.pack_into('<H', c.header, 26, 3); struct.pack_into('<H', c.header, 30, 9); return c
c = v3(cfb.CFB(open(SRC, 'rb').read())); cfb.write(c, d + '/base.rte'); raw = open(d + '/base.rte', 'rb').read()
o = olefile.OleFileIO(d + '/base.rte'); print('base v3 ok, streams', len(o.listdir()), 'size', len(raw), 'nfat', struct.unpack_from('<I', raw, 44)[0]); o.close()
c0 = cfb.CFB(raw); big = max(c0.streams(), key=lambda k: len(c0.streams()[k].data)); base_total = (len(raw) - 512) // 512
bad = n = 0; seen = set()
def run(es, jit):
    global bad, n
    c = cfb.CFB(raw); st = c.streams(); add = es * 512 + jit
    st[big].data = bytes(st[big].data) + hashlib.sha256(str(add).encode()).digest() * (add // 32) + b'Z' * (add % 32)
    p = d + '/o.rte'; cfb.write(c, p); out = open(p, 'rb').read(); n += 1
    nfat, dstart, _, _, _, _, difstart, ndif = struct.unpack_from('<8I', out, 44); err = []
    try:
        ol = olefile.OleFileIO(p)
        for k in st:
            if ol.openstream(k.split('/')).read() != bytes(st[k].data): err.append('olefile mismatch ' + k)
        ol.close()
    except Exception as e: err.append('olefile ' + repr(e)[:150])
    try:
        s2 = cfb.CFB(out).streams()
        for k in st:
            if bytes(s2[k].data) != bytes(st[k].data): err.append('cfb mismatch ' + k)
    except Exception as e: err.append('cfb ' + repr(e)[:150])
    key = (nfat, ndif)
    if err or key not in seen: print('sectors', (len(out) - 512) // 512, 'nfat', nfat, 'ndif', ndif, 'difstart', hex(difstart), 'ERR' if err else 'ok', err[:2], flush=True)
    seen.add(key); bad += bool(err)
for target in (109 * 128, (109 + 127) * 128, (109 + 254) * 128):
    for delta in (-140, -125, -110, 110, 125, 140):
        es = target + delta - base_total
        if es > 0: run(es, (delta % 7) * 61)
import shutil; shutil.rmtree(d, True)
assert bad == 0 and n >= 15 and {k[1] for k in seen} >= {0, 1, 2, 3}, (n, bad, sorted(seen))
print('cfb DIFAT boundaries ok', n, 'runs', sorted(seen))
