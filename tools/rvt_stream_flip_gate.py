"""Per-stream flip check: for EVERY CFB stream of FILE flip ONE bit in the middle byte of the stream (xor 0x10, located in the container file, mini-stream streams included) and hand the file to the save gate as 'writer output' with an empty manifest.
Expected: refused, or PADDING_ONLY (all streams byte-identical, impossible here because a stream byte changed). Accepted = ESCAPE (severity 1) unless the stream is on the known tolerated list (printed). Aggregate output only.  usage: tools/rvt_stream_flip_gate.py FILE [XOR=0x10] [POS=0.5]  (POS: fraction of the stream length, 0 = first byte, 0.999 = last)"""
import os, sys, tempfile, shutil, json
_T = tempfile.mkdtemp(dir=os.environ.get('TMPDIR')); os.environ['SAVEGATE_JOURNAL'] = _T + '/j'; os.environ['SAVEGATE_CACHE'] = _T + '/c'; os.environ['RVTBALLET_SNAPSHOT_CACHE'] = _T + '/snap'
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')); sys.path.insert(0, os.path.expanduser('~/rvt-research/write-lab'))
from rvtballet import save
import cfb
src = os.path.join(_T, 'src.rvt'); shutil.copy(sys.argv[1], src); b = open(src, 'rb').read(); x = int(sys.argv[2], 0) if len(sys.argv) > 2 else 0x10; POS = float(sys.argv[3]) if len(sys.argv) > 3 else 0.5
c = cfb.CFB(b); ss = c.ss; ss_sec = lambda s: (s + 1) * ss
def mid_offset(e):
    m = min(e.size - 1, int(e.size * POS))
    if e.size >= c.cutoff:
        s = e.start
        for _ in range(m // ss): s = c.fat[s]
        return ss_sec(s) + m % ss
    ms = e.start                                  # mini stream: sector chain in the mini FAT, then the root stream chain
    for _ in range(m // c.mss): ms = c.minifat[ms]
    pos = ms * c.mss + m % c.mss; s = c.entries[0].start
    for _ in range(pos // ss): s = c.fat[s]
    return ss_sec(s) + pos % ss
ss_obj = save.SaveSessions(); res = {}
for e in c.entries:
    if e.type != 2 or e.size < 2: continue
    name = c.path(e); o = mid_offset(e); y = bytearray(b); y[o] ^= x; dest = os.path.join(_T, 'o.rvt')
    try: save.save_as(ss_obj, 'm', src, dest, new_bytes=bytes(y), manifest={'modified': []}); res[name] = 'ACCEPTED (ESCAPE unless tolerated)'; os.remove(dest)
    except Exception as ex: res[name] = 'refused ' + type(ex).__name__ + ': ' + str(ex)[:90].replace('\n', ' ')
print(json.dumps(res, indent=1)); shutil.rmtree(_T, ignore_errors=True)
