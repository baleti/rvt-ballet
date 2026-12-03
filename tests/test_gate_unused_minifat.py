"""c6x-rvtwrite 247: mini FAT entries past the end of the mini stream (root size // 64) are read by nothing; a flip at mini FAT byte 2564 of a 2024 .rte was ACCEPTED (PADDING_ONLY, random flip sweep). Now each must be FREESECT or equal to the source's.
Synthetic 2024/2025/2026 .rte (local): flip bit 5 of unused entries (first unused, 641 where present, last): detected, accepted with RVTBALLET_SLACK_GATE=0 (pre-fix), refused with the gate on; the unchanged file passes."""
import os, sys, struct, tempfile
T = tempfile.mkdtemp(); os.environ['SAVEGATE_JOURNAL'] = T + '/j'; os.environ['SAVEGATE_CACHE'] = T + '/c'; os.environ['RVTBALLET_SNAPSHOT_CACHE'] = T + '/snap'
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')); sys.path.insert(0, os.path.expanduser('~/rvt-research/write-lab'))
from rvtballet import save
import cfb
done = 0
for f in ('control_2024', 'gendel_2025', 'gendel_2026'):
    S = os.path.expanduser('~/c3x-codexlab-oracle/c9x_%s.rte' % f)
    if not os.path.exists(S): continue
    src = open(S, 'rb').read(); c = cfb.CFB(src); per = c.ss // 4
    used = c.entries[0].size // c.mss; assert len(c.minifat) > used + 2, 'no unused mini FAT entries in ' + f
    ms = struct.unpack_from('<I', src, 60)[0]; chain = []
    while ms < 0xFFFFFFF0: chain.append(ms); ms = c.fat[ms]
    assert save._unused_minifat_changed(src, src) == '', 'control flagged ' + f
    save._refuse_bad_output(src, ref=src)
    _o = os.path.join(T, 'w.rte'); cfb.write(c, _o); _w = open(_o, 'rb').read()      # the writer's own container (unused mini FAT entries filled with 0, Revit opened these in the VM) must not be refused
    assert save._unused_minifat_changed(_w, src) == '', 'over-refusal: writer-shaped file flagged in ' + f
    for i in sorted({used, min(641, len(c.minifat) - 1), len(c.minifat) - 1}):
        o = (chain[i // per] + 1) * c.ss + 4 * (i % per); b = bytearray(src); b[o] ^= 0x20
        assert save._unused_minifat_changed(bytes(b), src) == 'entry %d' % i, 'not detected: %s entry %d' % (f, i)
        os.environ['RVTBALLET_SLACK_GATE'] = '0'; save._refuse_bad_output(bytes(b), ref=src)      # pre-fix: accepted (fails here without the fix)
        os.environ['RVTBALLET_SLACK_GATE'] = '1'
        try: save._refuse_bad_output(bytes(b), ref=src); raise SystemExit('accepted: %s entry %d' % (f, i))
        except save.OutputUnreadable: done += 1
print('OK unused mini FAT flips refused:', done)
