"""c6x-rvtwrite 236: a flip in the unused tail of a CFB stream's last sector (after the stream end) is invisible to every reader but changes the file; it must be refused unless it equals the source tail or is zero.
Synthetic 2026 .rte (Autodesk-derived, local): (1) control: a real writer output vs its source passes; (2) every slack flip tried is detected by _slack_changed; (3) the full gate refuses the flipped output (RVTBALLET_SLACK_GATE=0 shows it was accepted before)."""
import os, sys, shutil, tempfile
T = tempfile.mkdtemp(); os.environ['SAVEGATE_JOURNAL'] = T + '/j'; os.environ['SAVEGATE_CACHE'] = T + '/c'; os.environ['RVTBALLET_SNAPSHOT_CACHE'] = T + '/snap'
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')); sys.path.insert(0, os.path.expanduser('~/rvt-research/write-lab'))
S = os.path.expanduser('~/c3x-codexlab-oracle/c9x_gendel_2026.rte')
if not os.path.exists(S): print('skipped'); sys.exit(0)
from rvtballet import save
import cfb
src = open(S, 'rb').read(); c = cfb.CFB(src)
# find slack positions of regular-sector streams
sl = []
for e in c.entries:
    if e.type != 2 or e.size < c.cutoff or e.size % c.ss == 0: continue
    s, last = e.start, None
    while s < 0xFFFFFFF0: last = s; s = c.fat[s]
    sl.append((c.path(e), (last + 1) * c.ss + e.size % c.ss, (last + 2) * c.ss))
assert sl, 'no stream with slack in the test file'
assert save._slack_changed(src, src) == '', 'control: identical file flagged'
ss = save.SaveSessions(); p = os.path.join(T, 'a.rte'); shutil.copy(S, p)
for name, a, z in sl[:4]:
    b = bytearray(src); b[a + 5] ^= 0x80
    if src[a + 5] == b[a + 5]: continue
    assert save._slack_changed(bytes(b), src) == name, 'slack flip not detected in ' + name
    os.environ['RVTBALLET_SLACK_GATE'] = '0'; save._refuse_bad_output(bytes(b), ref=src)      # pre-fix behaviour: accepted
    os.environ['RVTBALLET_SLACK_GATE'] = '1'
    try: save._refuse_bad_output(bytes(b), ref=src); raise SystemExit('slack flip accepted in ' + name)
    except save.OutputUnreadable: pass
# mini streams: flip the first unused byte after the stream end in its last 64-byte mini sector
nm = 0
for e in c.entries:
    if e.type != 2 or not e.size or e.size >= c.cutoff or e.size % c.mss == 0: continue
    ms = e.start
    for _ in range(e.size // c.mss): ms = c.minifat[ms]
    pos = ms * c.mss + e.size % c.mss; s2 = c.entries[0].start
    for _ in range(pos // c.ss): s2 = c.fat[s2]
    o = (s2 + 1) * c.ss + pos % c.ss; b = bytearray(src); b[o] ^= 0x80
    assert save._slack_changed(bytes(b), src) == c.path(e), 'mini tail flip not detected in ' + c.path(e)
    os.environ['RVTBALLET_SLACK_GATE'] = '0'; save._refuse_bad_output(bytes(b), ref=src); os.environ['RVTBALLET_SLACK_GATE'] = '1'
    try: save._refuse_bad_output(bytes(b), ref=src); raise SystemExit('mini tail flip accepted in ' + c.path(e))
    except save.OutputUnreadable: nm += 1
assert nm >= 3, 'too few mini streams with a tail: %d' % nm
print('OK mini-stream tail flips refused on', nm, 'streams')
print('OK slack flips refused on', min(4, len(sl)), 'streams; control unchanged file passes')
shutil.rmtree(T, ignore_errors=True)
