"""c6x-rvtwrite 248: bytes 512..4095 of the 4096-byte header sector of a v4 CFB are padding read by nothing; a random flip at offset 1549 of a 2024 .rte was ACCEPTED. Now they must be zero or equal to the source.
Synthetic 2024/2025/2026 .rte (local): flips at 512, 1549, 4095: accepted with RVTBALLET_SLACK_GATE=0 (pre-fix), refused with the gate on; unchanged and writer-shaped (cfb.write) files pass."""
import os, sys, tempfile
T = tempfile.mkdtemp(); os.environ['SAVEGATE_JOURNAL'] = T + '/j'; os.environ['SAVEGATE_CACHE'] = T + '/c'; os.environ['RVTBALLET_SNAPSHOT_CACHE'] = T + '/snap'
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')); sys.path.insert(0, os.path.expanduser('~/rvt-research/write-lab'))
from rvtballet import save
import cfb
n = 0
for f in ('control_2024', 'gendel_2025', 'gendel_2026'):
    S = os.path.expanduser('~/c3x-codexlab-oracle/c9x_%s.rte' % f)
    if not os.path.exists(S): continue
    src = open(S, 'rb').read(); c = cfb.CFB(src); assert c.ss == 4096, 'test file is not v4'
    save._refuse_bad_output(src, ref=src)
    _o = os.path.join(T, 'w.rte'); cfb.write(c, _o); w = open(_o, 'rb').read(); save._refuse_bad_output(w, ref=src)      # writer-shaped: must pass
    for o in (512, 1549, 4095):
        b = bytearray(src); b[o] ^= 0x04
        os.environ['RVTBALLET_SLACK_GATE'] = '0'; save._refuse_bad_output(bytes(b), ref=src)      # pre-fix: accepted
        os.environ['RVTBALLET_SLACK_GATE'] = '1'
        try: save._refuse_bad_output(bytes(b), ref=src); raise SystemExit('accepted: %s offset %d' % (f, o))
        except save.OutputUnreadable: n += 1
print('OK header padding flips refused:', n)
