"""gzcheck.member_report must stop at a member that inflates past 256 MB instead of allocating it whole. Synthetic, no Revit file."""
import os, sys, zlib, struct, resource
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from rvtballet import gzcheck
HDR = bytes.fromhex('1f8b080000000000000b')
def member(raw):
    c = zlib.compressobj(9, zlib.DEFLATED, -15); z = c.compress(raw) + c.flush()
    return HDR + z + struct.pack('<II', zlib.crc32(raw) & 0xffffffff, len(raw) & 0xffffffff)
seen, bad, stop = gzcheck.member_report(member(b'abc' * 1000) + b'\0' * 40, 0)
assert (seen, bad) == (1, []), (seen, bad, stop)
resource.setrlimit(resource.RLIMIT_AS, (700 << 20, 700 << 20))
z = member(b'\0' * (600 << 20))
seen, bad, stop = gzcheck.member_report(z, 0)
print('bomb:', seen, bad, stop); assert seen == 0 and stop == 0
