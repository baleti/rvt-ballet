"""CFB reader must fail fast (exception, no hang, no giant allocation) on hostile OLE header/FAT/directory fields. Mutations of a small synthetic compound file: each header u32, FAT entries pointing to themselves, directory links to themselves."""
import os, sys, struct, signal, resource, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from rvtballet.edit import WL
sys.path.insert(0, WL)
import cfb
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
resource.setrlimit(resource.RLIMIT_AS, (3 << 30, 3 << 30))
def alarm(*a): raise SystemExit('HANG')
signal.signal(signal.SIGALRM, alarm)
# base file: reuse the builder of test_cfb_dir_loop without running its checks
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'test_cfb_dir_loop.py')).read().split('good = build()')[0]
ns = {'__file__': __file__}; exec(src, ns); good = ns['build'](3)
muts = []
for off in range(0x18, 0x4C, 4):
    for v in (0, 1, 2, 0xFFFFFFF0, 0xFFFFFFFC, 0xFFFFFFFF, 0x7FFFFFFF):
        b = bytearray(good); struct.pack_into('<I', b, off, v); muts.append(('hdr%x=%x' % (off, v), bytes(b)))
for k in (0, 1, 2, 3, 127):
    b = bytearray(good); struct.pack_into('<I', b, 512 + 4 * k, 1 if k == 1 else k); muts.append(('fat%d-self' % k, bytes(b)))
for fld in (68, 72, 76):
    for ent in (0, 1, 2):
        b = bytearray(good); struct.pack_into('<I', b, 1024 + 128 * ent + fld, ent); muts.append(('dir%d.%d-self' % (ent, fld), bytes(b)))
bad = 0
for name, buf in muts:
    t = time.time(); signal.alarm(20)
    try: cfb.CFB(buf).streams(); r = 'read'
    except SystemExit: r = 'HANG'
    except BaseException as e: r = type(e).__name__
    signal.alarm(0); dt = time.time() - t
    if r == 'HANG' or r == 'MemoryError' or dt > 5: bad += 1; print('BAD', name, r, '%.1fs' % dt)
print('mutations', len(muts), 'bad', bad)
assert not bad
