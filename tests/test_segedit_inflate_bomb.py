"""segedit.member_raw must not inflate a gzip member past its declared ISIZE (a damaged/hostile member used to be inflated in full, hundreds of MB, before the ISIZE check refused it). Synthetic member, no Revit file."""
import os, sys, zlib, struct, resource
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from rvtballet import segedit
HDR = bytes.fromhex('1f8b080000000000000b')
def member(raw, declared):
    c = zlib.compressobj(9, zlib.DEFLATED, -15); z = c.compress(raw) + c.flush()
    return HDR + z + struct.pack('<II', zlib.crc32(raw) & 0xffffffff, declared)
cls = next(v for k, v in vars(segedit).items() if isinstance(v, type) and hasattr(v, 'member_raw'))
def run(raw, declared):
    z = member(raw, declared); o = object.__new__(cls); o.mem = [(0, len(z), declared, len(z))]; o.name = 'synthetic'; o.payload = lambda a, n: z[a:a + n]
    try: o.member_raw(0); return 'ok'
    except segedit.Refused: return 'refused'
assert run(b'abc' * 1000, 3000) == 'ok', 'honest member must read'
resource.setrlimit(resource.RLIMIT_AS, (1 << 30, 1 << 30))      # 1 GB: inflating 3 GB in full would raise MemoryError, not Refused
r = run(b'\0' * (700 << 20), 1000)  # 700 MB of zeros declared as 1000 bytes
print('bomb member:', r); assert r == 'refused'
