"""A zeroed OLE directory sector must make the CFB reader fail fast (it used to loop forever and grow to GBs, hanging every open and save of such a file). Synthetic: no Revit file needed."""
import os, sys, struct, signal
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from rvtballet.edit import WL
sys.path.insert(0, WL)
import cfb
def build(n_extra=3):
    # minimal v3 compound file: header, 1 FAT sector, 1 directory sector (root + n_extra streams)
    S = 512; END = 0xFFFFFFFE; FREE = 0xFFFFFFFF; NS = 0xFFFFFFFF
    hdr = bytearray(512); hdr[:8] = bytes.fromhex('D0CF11E0A1B11AE1')
    struct.pack_into('<HHHHH', hdr, 0x18, 0x3E, 3, 0xFFFE, 9, 6)
    struct.pack_into('<I', hdr, 0x2C, 1); struct.pack_into('<I', hdr, 0x30, 1); struct.pack_into('<I', hdr, 0x38, 4096)
    struct.pack_into('<II', hdr, 0x3C, END, 0); struct.pack_into('<II', hdr, 0x44, END, 0)
    hdr[0x4C:0x50] = struct.pack('<I', 0); hdr[0x50:0x200] = struct.pack('<I', FREE) * 108
    fat = [FREE] * 128; fat[0] = 0xFFFFFFFD; fat[1] = END
    def ent(name, typ, l, r, c):
        e = bytearray(128); nm = (name + '\0').encode('utf-16le'); e[:len(nm)] = nm
        struct.pack_into('<H', e, 64, len(nm)); e[66] = typ; e[67] = 1; struct.pack_into('<III', e, 68, l, r, c); struct.pack_into('<I', e, 116, END if typ != 5 else END); return bytes(e)
    d = ent('Root Entry', 5, NS, NS, NS if n_extra == 0 else 1) + b''.join(ent('s%d' % i, 2, NS, NS, NS) for i in range(n_extra))
    d = d.ljust(512, b'\0')
    return bytes(hdr) + struct.pack('<128I', *fat) + d
good = build()
cfb.CFB(good).streams()          # the intact file reads
bad = bytearray(good); bad[1024:1536] = b'\0' * 512
def boom(*a): raise SystemExit('HANG: reading a zeroed directory sector did not finish in 20 s')
signal.signal(signal.SIGALRM, boom); signal.alarm(20)
try:
    cfb.CFB(bytes(bad)).streams(); r = 'read'
except Exception as e: r = 'refused'
signal.alarm(0)
print('zeroed directory sector:', r)
