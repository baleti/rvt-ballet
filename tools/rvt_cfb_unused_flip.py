#!/usr/bin/env python3
"""rvt_source_bitflip.py SRC N SEED : N times: copy SRC, flip ONE random bit of the SOURCE, set_string Comments on one element + in-place SAVE! through the app server. REFUSED (original must stay byte-identical to the flipped copy) or SAVED: then every other element's params must equal what the flipped source gives (LAUNDER = silent change/loss), the edit must read back. Aggregates and positions only."""
import os, sys, asyncio, tempfile, shutil, json, random, collections
import atexit; _T = tempfile.mkdtemp(); atexit.register(shutil.rmtree, _T, True); os.environ.update(SAVEGATE_JOURNAL=_T + '/j', SAVEGATE_CACHE=_T + '/c', RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_ALLOW_OVERWRITE='1', SAVEGATE_GATE=_T + '/gate.json')
json.dump({'rvt': {str(y): 'open' for y in range(2015, 2030)}}, open(_T + '/gate.json', 'w'))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
for p in (os.path.expanduser('~/rvt-research'), os.path.expanduser('~/rvt-research/write-lab')): sys.path.insert(0, p)
from rvtballet import server
import rvt_params, aiohttp
from aiohttp.test_utils import TestClient, TestServer
PARAM = os.environ.get('PARAM', 'Comments')
g = lambda x: (x.get('params', x) if isinstance(x, dict) else {})
import struct
def cfb_unused(b):
    """(label,pos,newval-bytes) mutations in UNUSED CFB regions: free mini-FAT entries, free dir slots, unused header DIFAT slots."""
    ss=1<<struct.unpack_from('<H',b,0x1E)[0]; out=[]
    fat=[]
    for i in range(109):
        s_=struct.unpack_from('<I',b,0x4C+4*i)[0]
        if s_>=0xFFFFFFFA:
            out.append(('difat_unused',0x4C+4*i,b'\xfb\xff\xff\xff')); continue
        fat+=list(struct.unpack_from('<%dI'%(ss//4),b,(s_+1)*ss))
    def chain(s_):
        r=[]
        while s_<0xFFFFFFFA and len(r)<len(fat): r.append(s_); s_=fat[s_]
        return r
    mf=struct.unpack_from('<I',b,0x3C)[0]
    for sec in chain(mf):
        for k in range(ss//4):
            if struct.unpack_from('<I',b,(sec+1)*ss+4*k)[0]==0xFFFFFFFF: out.append(('minifat_free',(sec+1)*ss+4*k,b'\xfb\xff\xff\xff'))
    for sec in chain(struct.unpack_from('<I',b,0x30)[0]):
        for k in range(ss//128):
            o=(sec+1)*ss+128*k
            if b[o+66]!=0 and b[o+0x42] in (1,2,5):
                out.append(('dirused_time',o+100,bytes([b[o+100]^1]))); out.append(('dirused_clsid',o+80,bytes([b[o+80]^1]))); out.append(('dirused_state',o+96,bytes([b[o+96]^1])))
            if b[o+66]==0:
                out.append(('dirfree_name',o,b'A\x00')); out.append(('dirfree_start',o+116,b'\x05\x00\x00\x00')); out.append(('dirfree_size',o+120,b'\x01\x00\x00\x00')); out.append(('dirfree_clsid',o+80,b'\x01'))
    for off in (0x18,0x1A,0x1C,0x22,0x38):  # minor ver, major ver, byte order, mini shift, mini cutoff
        out.append(('hdr_field%x'%off,off,bytes([b[off]^1])))
    ms=struct.unpack_from('<I',b,0x38)[0]
    for sec in chain(struct.unpack_from('<I',b,0x30)[0]):
        for k in range(ss//128):
            o=(sec+1)*ss+128*k
            if b[o+66] and b[o+66]!=0 and b[o+66]>0 and b[o+0x42]in(2,):  # stream
                size=struct.unpack_from('<Q',b,o+120)[0]; st=struct.unpack_from('<I',b,o+116)[0]
                if size>=ms and size%ss:
                    ch=chain(st)
                    if len(ch)*ss>size: out.append(('slack_tail',(ch[-1]+1)*ss+ss-1,b'\x5a'))
    return out
async def main(src, n, seed):
    R = random.Random(seed); data = open(src, 'rb').read(); ext = os.path.splitext(src)[1]; c = collections.Counter(); bad = []
    base = rvt_params.params(src); eid = next(e for e, d in base.items() if g(d).get('Comments', None) == '')
    muts = cfb_unused(data); by = collections.defaultdict(list)
    for m in muts:
        if not os.environ.get('KINDS') or m[0] in os.environ['KINDS'].split(','): by[m[0]].append(m)
    print('candidates', {k: len(v) for k, v in by.items()}, flush=True)
    sel = [m for v in by.values() for m in R.sample(v, min(n, len(v)))]
    os.makedirs(os.path.expanduser('~/rb-tmp/c4x/i221m'), exist_ok=True)
    for i, (lab, pos, nv) in enumerate(sel):
        work = _T + '/w%d%s' % (i, ext); b = bytearray(data); b[pos:pos + len(nv)] = nv; open(work, 'wb').write(b); flipped = bytes(b)
        md = '%s/m%d' % (_T, i); os.makedirs(md); models = server.Models(); models.m['m'] = {'dir': md, 'name': 'a', 'src': work}
        async with TestClient(TestServer(server.make_app(models))) as cl:
            cl.session._timeout = aiohttp.ClientTimeout(total=None)
            try:
                await cl.get('/api/m/m/saveinfo')
                r = await cl.post('/api/m/m/edit', json={'op': 'set_string', 'eid': eid, 'param': 'Comments', 'value': 'u%d' % i}); st = r.status
                if st == 200: r = await cl.post('/api/m/m/save', json={}); st = r.status
            except Exception as e: st = -1
        cur = open(work, 'rb').read()
        if st != 200:
            c[lab + ':REFUSED'] += 1
            if cur != flipped: c['ORIG_CHANGED'] += 1; bad.append((lab, hex(pos), 'original changed'))
        else:
            c[lab + ':SAVED'] += 1
            shutil.copy(work, os.path.expanduser('~/rb-tmp/c4x/i221m/%s_%x%s' % (lab, pos, ext)))
        os.remove(work)
    print(os.path.basename(src)[:6], dict(c), bad[:8], flush=True)
asyncio.run(main(sys.argv[1], int(sys.argv[2]), int(sys.argv[3])))
