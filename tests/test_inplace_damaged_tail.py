"""In-place SAVE! (Comments edit) on sources damaged at the tail (cut by one sector, cut by 4 KB, last 4 KB zeroed) or in the OLE structure (first directory sector zeroed, first FAT entry flipped, header magic broken). The gate must refuse and leave the (damaged) file byte-identical; an accepted save would be an ESCAPE (damaged input blessed)."""
import os, sys, json, shutil, hashlib, tempfile
T = tempfile.mkdtemp()
os.environ.update(SAVEGATE_JOURNAL=T + '/j', SAVEGATE_CACHE=T + '/c', RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_ALLOW_OVERWRITE='1', SAVEGATE_GATE=T + '/g.json')
json.dump({'rvt': {'*': 'open'}}, open(T + '/g.json', 'w'))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
SRC = os.path.expanduser('~/rvt-research/write-lab/scenes/classtests/2026_writer_sheets1.rte')
from rvtballet import save
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
def cut(n):
    def f(p): os.truncate(p, os.path.getsize(p) - n)
    return f
def zero(n):
    def f(p):
        s = os.path.getsize(p)
        with open(p, 'r+b') as h: h.seek(s - n); h.write(b'\x00' * n)
    return f
import struct
def ole_zero_dir(p):
    with open(p, 'r+b') as h:
        hd = h.read(512); sec = 1 << struct.unpack_from('<H', hd, 0x1E)[0]; d = struct.unpack_from('<I', hd, 0x30)[0]; h.seek(sec * (d + 1)); h.write(b'\x00' * sec)
def ole_flip_fat(p):
    with open(p, 'r+b') as h:
        hd = h.read(512); sec = 1 << struct.unpack_from('<H', hd, 0x1E)[0]; f = struct.unpack_from('<I', hd, 0x4C)[0]; h.seek(sec * (f + 1) + 4 * 3); b = h.read(4); h.seek(sec * (f + 1) + 4 * 3); h.write(bytes(x ^ 0x5A for x in b))
def ole_magic(p):
    with open(p, 'r+b') as h: h.write(b'\x00')
try:
    if not os.path.exists(SRC) or not save.SaveSessions().available: print('skip')
    else:
        bad = 0
        for name, mut in (('cut512', cut(512)), ('cut4096', cut(4096)), ('zero4096', zero(4096)), ('dirzero', ole_zero_dir), ('fatflip', ole_flip_fat), ('nomagic', ole_magic)):
            d = T + '/' + name; os.makedirs(d); p = d + '/a.rte'; shutil.copy(SRC, p); mut(p); h0 = sha(p)
            try:
                ss = save.SaveSessions(); ss.doc('m1', p); save.add_edit(ss, 'm1', p, {'op': 'set_string', 'eid': 281147, 'param': 'Comments', 'value': 'dmg'})
                save.save_overwrite(ss, 'm1', p); res = 'SAVED'
            except BaseException as e: res = 'REFUSED ' + type(e).__name__ + ': ' + str(e)[:140].replace('\n', ' ')
            ok = res.startswith('REFUSED') and sha(p) == h0; bad += not ok
            print(name, 'ok' if ok else 'ESCAPE/CHANGED', res, flush=True)
        assert not bad, bad
        print('damaged in-place: all refused, files untouched')
finally: shutil.rmtree(T, True)
