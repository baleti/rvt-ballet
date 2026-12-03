"""Tail (slack) flip check of the save gate: for EVERY CFB stream whose size is not a whole number of sectors (regular) or mini sectors (mini stream) flip bit 7 of the FIRST and of the LAST unused byte after the stream end in its last (mini) sector, hand the file to the gate as writer output with an empty manifest. Expected: refused (c6x-rvtwrite 236 slack rule). Accepted = ESCAPE candidate (classify). usage: tools/rvt_slack_flip_gate.py FILE"""

import os, sys, tempfile, shutil, json
_T = tempfile.mkdtemp(dir=os.environ.get('TMPDIR')); os.environ['SAVEGATE_JOURNAL'] = _T + '/j'; os.environ['SAVEGATE_CACHE'] = _T + '/c'; os.environ['RVTBALLET_SNAPSHOT_CACHE'] = _T + '/snap'
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')); sys.path.insert(0, os.path.expanduser('~/rvt-research/write-lab'))
from rvtballet import save
import cfb
src = os.path.join(_T, 'src.rvt'); shutil.copy(sys.argv[1], src); b = open(src, 'rb').read()
c = cfb.CFB(b); ss = c.ss; ss_sec = lambda s: (s + 1) * ss
def tails(e):
    """file offsets of the first and the last unused byte after the stream end, or []"""
    unit = ss if e.size >= c.cutoff else c.mss
    if e.size % unit == 0: return []
    n = e.size // unit; last_in = e.size % unit; res = []
    for k in (last_in, unit - 1):
        pos_in_stream = n * unit + k
        if e.size >= c.cutoff:
            s = e.start
            for _ in range(n): s = c.fat[s]
            res.append(ss_sec(s) + k)
        else:
            ms = e.start
            for _ in range(n): ms = c.minifat[ms]
            pos = ms * c.mss + k; s = c.entries[0].start
            for _ in range(pos // ss): s = c.fat[s]
            res.append(ss_sec(s) + pos % ss)
    return res
ss_obj = save.SaveSessions(); res = {}; acc = []; n = 0
for e in c.entries:
    if e.type != 2 or e.size < 1: continue
    for o in tails(e):
        y = bytearray(b); y[o] ^= 0x80; dest = os.path.join(_T, 'o.rvt'); n += 1
        try: save.save_as(ss_obj, 'm', src, dest, new_bytes=bytes(y), manifest={'modified': []}); acc.append((c.path(e), o)); os.remove(dest)
        except Exception as ex: k = type(ex).__name__; res[k] = res.get(k, 0) + 1
print('CASES', n, 'REFUSED', res, 'ACCEPTED', acc); shutil.rmtree(_T, ignore_errors=True)
