"""rvt_linkadd_clone.py BEFORE OUT --inst ID [--new1 N --new2 N] [--witness AFTER.rvt]  (offline research, NOT wired to a save path, NOT Revit-verified)
Add one Revit-link INSTANCE by cloning the host's own existing instance (ID) and its companion record (ID+1) with fresh ids: no templates from another file.
Placement is generic (find_offsets: starts of the H, R and Z lists), the global streams come from rvt_linkadd_build.instance_add_auto, the two counters embedded in the instance record are bumped.
--witness (a Revit-made after-state) only supplies the clock word and the History GUID so the result can be compared; without it the clock is copied from the before file and the GUID is random."""
import sys, os, struct, zlib, argparse, re
os.environ.setdefault('RVT_GEOM', '1')
for p in ('~/rvt-research', '~/rvt-research/write-lab', '~/src/rvt-extract/tools', '~/pubprep/rvt-ballet/tools'): sys.path.insert(0, os.path.expanduser(p))
import olefile, rvtfmt, rvtw, wledit, rvt_linkadd_build as LB
def _hook(t, v, tb):
    if issubclass(t, SystemExit): raise v
    if issubclass(t, OSError): print('REFUSED: cannot read or write a file (%s); nothing written' % v); sys.exit(1)
    print('REFUSED: unsupported or unexpected file layout (%s: %s); nothing written' % (t.__name__, v)); sys.exit(1)
sys.excepthook = _hook
ap = argparse.ArgumentParser(); ap.add_argument('before'); ap.add_argument('out'); ap.add_argument('--inst', type=int, required=True)
ap.add_argument('--new1', type=int); ap.add_argument('--new2', type=int); ap.add_argument('--force', action='store_true', help='overwrite an existing OUT'); ap.add_argument('--witness'); ap.add_argument('--clock', type=int); ap.add_argument('--guid', help='32 hex chars (History entry)'); ap.add_argument('--rewrite-contents', action='store_true', help='EXPERIMENTAL: rewrite Contents (counters +1); default leaves it untouched because the 47 B footer changes per Revit save, is not understood, and the rewritten clone la_c failed to open in Revit 2024 (CArchiveException 105)')
a = ap.parse_args()
if os.path.realpath(a.before) == os.path.realpath(a.out): sys.exit('REFUSED: output equals input')
if os.path.lexists(a.out) and not a.force: sys.exit('REFUSED: output exists (use --force to overwrite it); nothing written')
GZ = b'\x1f\x8b\x08\x00'
# c1x-rvtlink 152: refuse a source whose compressed blocks already fail CRC/ECC (a flip in an untouched stream was otherwise cloned into the output and verify, which rebuilds from the same source, accepted it)
sys.path.insert(0, os.path.expanduser('~/src/rvt-ballet'))
from rvtballet import save as _save
_bad = _save.source_damage(open(a.before, 'rb').read())
if _bad: sys.exit('REFUSED: the source file is already damaged (%d compressed block(s) in %s fail their checksum); nothing written' % (len(_bad), ', '.join(sorted({k for k, _ in _bad}))))
def cat(x):
    r = []; i = x.find(GZ)
    while i >= 0:
        d = zlib.decompressobj(31); r.append(d.decompress(x[i:])); i = x.find(GZ, i + 4)
    return b''.join(r)
def pnum(f): return [s[1] for s in olefile.OleFileIO(f).listdir() if s[0] == 'Partitions'][0]
def lists(j, W=8):
    """-> (H, R, Z) dicts id -> (start, end) where end includes the trailing 4 bytes; plus list start offsets"""
    NEG = (1 << 64) - 1; p = 0; H = {}; R = {}; Z = {}
    while True:
        s = p; i = int.from_bytes(j[p:p + W], 'little'); L, = struct.unpack_from('<I', j, p + W); p += W + 4 + L; H[i] = (s, p + 4)
        if i == NEG: break
        p += 4
    o1 = p + 4
    o2 = None
    for D in (R, Z):
        if D is Z: o2 = p + 4
        while True:
            p += 4; s = p; i = int.from_bytes(j[p:p + W], 'little'); L, = struct.unpack_from('<I', j, p + W + 4); p += W + 8 + L; D[i] = (s, p + 4)
            if i == NEG: break
    return H, R, Z, o1, o2
pa = pnum(a.before)
part = cat(rvtw.Stream(olefile.OleFileIO(a.before).openstream('Partitions/' + pa).read()).payload)
if not (int.from_bytes(part[:8], 'little') < 2 ** 31 and int.from_bytes(part[8:12], 'little') < 4096): sys.exit('REFUSED: this file uses the 4-byte element-id partition layout of Revit 2021-2023; link add is implemented for the 8-byte layout (2024, 2026) only; nothing written')
H, R, Z, OFF1, OFF2 = lists(part)
I1, I2 = a.inst, a.inst + 1
for k in (I1, I2):
    if not (k in H and k in R and k in Z): sys.exit('REFUSED: record %d is not in all of H, R, Z of the partition (other partition or not a link instance pair)' % k)
mx = max(i for i in H if i != (1 << 64) - 1)
NEW1 = a.new1 or mx + 1; NEW2 = a.new2 or NEW1 + 1
def cut(D): return part[D[I1][0]:D[I1][1]] + part[D[I2][0]:D[I2][1]]
def remap(x):
    for o, n in ((I1, NEW1), (I2, NEW2)): x = x.replace(o.to_bytes(8, 'little'), n.to_bytes(8, 'little'))
    return x
lt0 = rvtfmt.inflate_stream(olefile.OleFileIO(a.before).openstream('Global/Latest').read())[1]
m = LB._CTR.search(lt0); old = m.group(3); new = str(int(old.decode('utf-16le')) + 1).encode('utf-16le')
def bump_body(b):
    pat = struct.pack('<I', len(old) // 2) + old; nn = struct.pack('<I', len(new) // 2) + new
    if b.count(pat) != 2: raise SystemExit('REFUSED: instance record holds %d counter fields (expected 2)' % b.count(pat))
    return b.replace(pat, nn)
def rebuild_bodies(x):
    out = bytearray(); o = 0
    for k in range(2):
        L = struct.unpack_from('<I', x, o + 12)[0]; body = x[o + 16:o + 16 + L]
        if k == 0: body = bump_body(body)
        hd = bytearray(x[o:o + 16]); struct.pack_into('<I', hd, 12, len(body)); struct.pack_into('<I', hd, 8, zlib.adler32(body) & 0xffffffff)
        out += hd + body + struct.pack('<I', len(body)); o += 16 + L + 4
    assert o == len(x); return bytes(out)
stubs, bodies, tab = remap(cut(H)), rebuild_bodies(remap(cut(R))), remap(cut(Z))
g = lambda s: rvtfmt.inflate_stream(olefile.OleFileIO(a.before).openstream(s).read())[1]
b_el, b_lt, b_in, b_hi = g('Global/ElemTable'), g('Global/Latest'), g('Global/DocumentIncrementTable'), g('Global/History')
if a.witness:
    wg = lambda s: rvtfmt.inflate_stream(olefile.OleFileIO(a.witness).openstream(s).read())[1]
    import rvt_incr_append as _R
    wi = wg('Global/DocumentIncrementTable'); i0 = _R.increment_append(b_in, 2, 0); dd = [i for i in range(min(len(i0), len(wi))) if i0[i] != wi[i]]
    clock = struct.unpack_from('<I', wi, dd[0])[0] if dd else 0      # the clock word differs between our zero and the witness
    guid = wg('Global/History'); c2 = guid.find(struct.pack('<I', struct.unpack_from('<I', guid, 14)[0]), 18); guid = guid[c2 + 4:c2 + 20]
else:
    import time; clock = int(time.time()); guid = os.urandom(16)      # the clock word is a unix timestamp in seconds (la 1794743818, ls 1795248222; grows between saves)
if a.clock is not None: clock = a.clock
if a.guid: guid = bytes.fromhex(a.guid)
el, lt, inc, hi = LB.instance_add_auto(b_el, b_lt, b_in, b_hi, I1, I2, NEW1, NEW2, clock, guid)
ed = wledit.Editor(a.before); pn = 'Partitions/' + pa; pt = ed.part(pn)
pt.replace(0, 0, stubs); pt.replace(OFF1, 0, bodies); pt.replace(OFF2, 0, tab)
ed.global_edit('Global/ElemTable', lambda raw: el); ed.global_edit('Global/Latest', lambda raw: lt)
ed.global_edit('Global/DocumentIncrementTable', lambda raw: inc); ed.global_edit('Global/History', lambda raw: hi)
pt.hdr_dn = 2
import cfb as _cfb; _w = _cfb.write; pw2 = str(int(pa) + 1)
def _wr(c, dst, *x, **k):
    e = c.streams()['Partitions/' + pa]; e.name = pw2; nb = (pw2 + '\0').encode('utf-16le'); e.raw = nb + bytes(e.raw[len(nb):64]) + struct.pack('<H', len(nb)) + bytes(e.raw[66:]); return _w(c, dst, *x, **k)
wledit.cfb.write = _wr
import uuid
# BasicFileInfo mirrors the save: increment counters (+1), the document GUID (= the new History entry); byte level, UTF-16 patterns (the text sits at an odd offset), equal length only
bfi = bytes(ed.m.c.streams()['BasicFileInfo'].data); U = lambda t: t.encode('utf-16le')
mi = re.search(U('Unique Document Increments: ') + rb'((?:[0-9]\x00)+)', bfi); old_inc = mi.group(1).decode('utf-16le'); new_inc = str(int(old_inc) + 1)
if len(new_inc) != len(old_inc): sys.exit('REFUSED: increment counter changes digit count (%s -> %s)' % (old_inc, new_inc))
gs = set(m.decode('utf-16le') for m in re.findall(U('x').replace(b'x\x00', b'') + rb'(?:[0-9a-f]\x00){8}-\x00(?:[0-9a-f]\x00){4}-\x00(?:[0-9a-f]\x00){4}-\x00(?:[0-9a-f]\x00){4}-\x00(?:[0-9a-f]\x00){12}', bfi)) - {'00000000-0000-0000-0000-000000000000'}
if len(gs) != 1: sys.exit('REFUSED: BasicFileInfo holds %d distinct document GUIDs' % len(gs))
old_g = gs.pop(); new_g = str(uuid.UUID(bytes_le=bytes(guid)))
nb_ = bytearray(bfi.replace(U(old_g), U(new_g)).replace(U('Unique Document Increments: ' + old_inc), U('Unique Document Increments: ' + new_inc)).replace(U('last reload latest: ' + old_inc), U('last reload latest: ' + new_inc)))
assert len(nb_) == len(bfi)
pos = nb_.find(U(new_g))
if pos < 8 or int.from_bytes(nb_[pos - 8:pos - 4], 'little') != int(old_inc) or int.from_bytes(nb_[pos - 4:pos], 'little') != 36: sys.exit('REFUSED: BasicFileInfo counter word in front of the GUID not found')
nb_[pos - 8:pos - 4] = int(new_inc).to_bytes(4, 'little')
pat = struct.pack('<I', len(old_inc)) + U(old_inc); k = nb_.find(pat)
if k >= 0 and nb_.count(pat) == 1: nb_[k:k + len(pat)] = struct.pack('<I', len(new_inc)) + U(new_inc)
elif nb_.count(pat) > 1: sys.exit('REFUSED: ambiguous increments text field')
ed.m.c.streams()['BasicFileInfo'].data = bytes(nb_)
# Contents: u32 in front of the gzip blob (+1 per save) and 10 counter words (156..188 step 4, 196) of the blob (+1 each); identical rule on 3 Revit-made pairs of 2 hosts (decompressed content byte equal; deflate bytes differ)
import zlib as _z
cc = bytes(ed.m.c.streams()['Contents'].data); gi = cc.find(b'\x1f\x8b')
if gi < 4: sys.exit('REFUSED: Contents has no gzip blob')
_do = _z.decompressobj(31); cd = bytearray(_do.decompress(cc[gi:])); footer = _do.unused_data      # bytes after the gzip member (>= 42 in genuine files) are kept
if len(cd) != 240: sys.exit('REFUSED: unexpected Contents blob size %d' % len(cd))
for k in list(range(156, 192, 4)) + [196]: struct.pack_into('<I', cd, k, struct.unpack_from('<I', cd, k)[0] + 1)
ch = bytearray(cc[:gi]); struct.pack_into('<I', ch, gi - 4, struct.unpack_from('<I', ch, gi - 4)[0] + 1)
co = _z.compressobj(6, _z.DEFLATED, -15); raw = co.compress(bytes(cd)) + co.flush()
ed.m.c.streams()['Contents'].data = bytes(ch) + cc[gi:gi + 10] + raw + struct.pack('<II', _z.crc32(bytes(cd)) & 0xffffffff, len(cd)) + footer
if not a.rewrite_contents: ed.m.c.streams()['Contents'].data = cc
ed.save(a.out + '.part'); os.replace(a.out + '.part', a.out); print('saved', a.out, 'new ids', NEW1, NEW2)
