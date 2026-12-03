"""c6x-rvtwrite 240: byte 127 (top byte of the size field) of every UNUSED directory entry (type 0) was accepted by the save gate (15 of 15 on a 2024 .rte): no reader looks at it. Now an unused entry must be all zero or equal to the source's slot.
Synthetic 2026 .rte (local): flip 0x80 at byte 127 and byte 5 of each unused entry: detected by _unused_dir_changed, accepted with RVTBALLET_SLACK_GATE=0 (the pre-fix behaviour), refused with the gate on; the unchanged file passes."""
import os, sys, struct, tempfile
T = tempfile.mkdtemp(); os.environ['SAVEGATE_JOURNAL'] = T + '/j'; os.environ['SAVEGATE_CACHE'] = T + '/c'; os.environ['RVTBALLET_SNAPSHOT_CACHE'] = T + '/snap'
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')); sys.path.insert(0, os.path.expanduser('~/rvt-research/write-lab'))
S = os.path.expanduser('~/c3x-codexlab-oracle/c9x_gendel_2026.rte')
if not os.path.exists(S): print('skipped'); sys.exit(0)
from rvtballet import save
import cfb
src = open(S, 'rb').read(); c = cfb.CFB(src)
ds = struct.unpack_from('<I', src, 48)[0]; slots = []; n = 0
while ds < 0xFFFFFFF0 and n < 10000:
    for k in range(c.ss // 128):
        o = (ds + 1) * c.ss + 128 * k
        if src[o + 66] == 0: slots.append(o)
    ds = c.fat[ds]; n += 1
assert len(slots) >= 3, 'test file has too few unused directory entries: %d' % len(slots)
assert save._unused_dir_changed(src, src) == '', 'control flagged'
save._refuse_bad_output(src, ref=src)
cnt = 0
for o in slots[:6]:
    for d in (127, 5):
        b = bytearray(src); b[o + d] ^= 0x80
        assert save._unused_dir_changed(bytes(b), src), 'not detected at %d+%d' % (o, d)
        os.environ['RVTBALLET_SLACK_GATE'] = '0'
        try: save._refuse_bad_output(bytes(b), ref=src)
        except save.OutputUnreadable: pass      # some bytes were already refused by older checks; byte 127 must pass with the new rule off
        os.environ['RVTBALLET_SLACK_GATE'] = '1'
        try: save._refuse_bad_output(bytes(b), ref=src); raise SystemExit('accepted at %d+%d' % (o, d))
        except save.OutputUnreadable: cnt += 1
os.environ['RVTBALLET_SLACK_GATE'] = '0'; b = bytearray(src); b[slots[0] + 127] ^= 0x80; save._refuse_bad_output(bytes(b), ref=src)      # fails without the fix: byte 127 accepted
print('OK unused directory entry flips refused:', cnt)
