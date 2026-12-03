"""ESCAPE sweep: N random single-bit flips in a file are handed to the gate as 'writer output' with an empty manifest. Every flip must be refused, or be PADDING_ONLY (all CFB streams byte-identical).
Anything else accepted = severity-1 ESCAPE. Aggregate output only.  usage: tools/rvt_flip_sweep.py FILE N [SEED]"""
import os, sys, tempfile, hashlib, shutil, random, collections, json
_T = tempfile.mkdtemp(dir=os.environ.get('TMPDIR')); os.environ['SAVEGATE_JOURNAL'] = _T + '/j'; os.environ['SAVEGATE_CACHE'] = _T + '/c'; os.environ['RVTBALLET_SNAPSHOT_CACHE'] = _T + '/snap'
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')); sys.path.insert(0, os.path.expanduser('~/rvt-research/write-lab'))
from rvtballet import save
import cfb
src = os.path.join(_T, 'src.rvt'); shutil.copy(sys.argv[1], src); b = open(src, 'rb').read(); n = len(b); rnd = random.Random(int(sys.argv[3]) if len(sys.argv) > 3 else 1)
import struct
_c = cfb.CFB(b); _ss = _c.ss; _role = {}
def _chain(s0):
    out = []
    while s0 < 0xFFFFFFF0 and len(out) < _c.nsectors + 5: out.append(s0); s0 = _c.fat[s0]
    return out
for _e in _c.entries:
    if _e.type == 2 and _e.size >= _c.cutoff:
        _ch = _chain(_e.start)
        for _i, _s in enumerate(_ch): _role[_s] = (_c.path(_e), 'stream-tail' if _i == len(_ch) - 1 and _e.size % _ss else 'stream-data')
    if _e.type == 5:
        for _s in _chain(_e.start): _role[_s] = ('ministream', 'mini-container')
for _s in _chain(struct.unpack_from('<I', b, 48)[0]): _role[_s] = ('directory', 'dir')
if struct.unpack_from('<I', b, 60)[0] < 0xFFFFFFF0:
    for _s in _chain(struct.unpack_from('<I', b, 60)[0]): _role[_s] = ('minifat', 'minifat')
for _i in range(struct.unpack_from('<I', b, 44)[0]): _role[struct.unpack_from('<I', b, 76 + 4 * _i)[0]] = ('fat', 'fat')
def role_of(o): return 'header' if o < _ss else '%s/%s@%d' % (*_role.get(o // _ss - 1, ('?', '?')), o % _ss)
streams = lambda x: {k: bytes(v.data) for k, v in cfb.CFB(x).streams().items()}; s0 = streams(b); ss = save.SaveSessions(); res = collections.Counter(); esc = []; pad = []
for i in range(int(sys.argv[2])):
    o = rnd.randrange(n); x = bytearray(b); x[o] ^= 1 << rnd.randrange(8); x = bytes(x); dest = os.path.join(_T, 'o.rvt')
    try: save.save_as(ss, 'm', src, dest, new_bytes=x, manifest={'modified': []}); r = 'accepted'; os.remove(dest)
    except Exception as e: r = type(e).__name__
    if r == 'accepted':
        try: eq = streams(x) == s0
        except Exception: eq = False
        r = 'PADDING_ONLY' if eq else 'ESCAPE'
        if r == 'ESCAPE': esc.append(o)
        else: pad.append((o, role_of(o)))
    res[r] += 1
print(json.dumps({'n': n, 'results': dict(res), 'escape_offsets': esc[:10], 'padding_roles': pad[:12]}))
shutil.rmtree(_T, ignore_errors=True)
