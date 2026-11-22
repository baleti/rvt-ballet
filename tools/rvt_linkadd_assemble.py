"""rvt_linkadd_assemble.py (offline research): rebuild la_a2 (link-INSTANCE add: 1542987 + CopyWatch 1542988) from la_a1 with our own stream builders
(rvt_linkadd_build + wlpart insertions) through the write-lab Editor save path. usage: assemble.py BEFORE.rvt AFTER_WITNESS.rvt OUT.rvt
The witness is only used to cut the 3 insertion templates and the guid/clock words (clone-and-patch); streams are then compared decompressed."""
import sys, os, struct
os.environ.setdefault('RVT_GEOM', '1')
for p in ('~/rvt-research', '~/rvt-research/write-lab', '~/src/rvt-extract/tools', '~/pubprep/rvt-ballet/tools'): sys.path.insert(0, os.path.expanduser(p))
import olefile, rvtfmt, rvtw, wledit, rvt_linkadd_build as LB
before, witness, out = sys.argv[1:4]
GZ = b'\x1f\x8b\x08\x00'
import zlib
def cat(x):
    r = []; i = x.find(GZ)
    while i >= 0:
        d = zlib.decompressobj(31); r.append(d.decompress(x[i:])); i = x.find(GZ, i + 4)
    return b''.join(r)
def pnum(f): return [s[1] for s in olefile.OleFileIO(f).listdir() if s[0] == 'Partitions'][0]
w = olefile.OleFileIO(witness); wg = lambda s: rvtfmt.inflate_stream(w.openstream(s).read())[1]
pa, pw = pnum(before), pnum(witness)
b_part = cat(rvtw.Stream(olefile.OleFileIO(before).openstream('Partitions/' + pa).read()).payload)
w_part = cat(rvtw.Stream(w.openstream('Partitions/' + pw).read()).payload)
# the 3 insertions (found by item 48): stubs at 0, bodies at first member boundary after the stub list, id-table entries at a later member boundary
def find_offsets(j, W=8):
    # generic placement rule (item 120, verified on 2 hosts): new element headers go at 0 (start of H), new record bodies at the start of R
    # (just after the H list terminator id=0xFF..FF + 4 pad), new id-table entries at the start of Z (after the R list terminator + 4)
    NEG = (1 << 64) - 1; p = 0
    while True:
        i = int.from_bytes(j[p:p + W], 'little'); L, = struct.unpack_from('<I', j, p + W); p += W + 4 + L
        if i == NEG: break
        p += 4
    o1 = p + 4
    while True:
        p += 4; i = int.from_bytes(j[p:p + W], 'little'); L, = struct.unpack_from('<I', j, p + W + 4); p += W + 8 + L
        if i == NEG: break
    return o1, p + 4
N1, N2, N3 = 390, 6032, 44
W1, W2 = find_offsets(w_part)          # witness (after-state) R / Z starts
stubs = w_part[:N1]; bodies = w_part[W1:W1 + N2]; tab = w_part[W2:W2 + N3]
OFF1, OFF2 = find_offsets(b_part)      # before-state R / Z starts (in before coordinates)
NEW1, NEW2 = int(os.environ.get('NEW1', 1542987)), int(os.environ.get('NEW2', 1542988))     # fresh ids for the instance / CopyWatch (witness ids 1542987/88)
def remap(x):
    for o, n in ((1542987, NEW1), (1542988, NEW2)): x = x.replace(o.to_bytes(8, 'little'), n.to_bytes(8, 'little'))
    return x
def restamp(bd):
    # body block = [id stamp len body][A][id stamp len body][A]; stamp = Adler32 of the record body
    bd = bytearray(bd); o = 0
    for _ in range(2):
        L = struct.unpack_from('<I', bd, o + 12)[0]; struct.pack_into('<I', bd, o + 8, zlib.adler32(bytes(bd[o + 16:o + 16 + L])) & 0xffffffff); o += 16 + L + 4
    assert o == len(bd), (o, len(bd)); return bytes(bd)
def place(bd):
    # instance record (first, 313 B body): basis 1.0 doubles at body-rel 217/249/281 (+16 header), origin xyz doubles at 289/297/305, link TYPE id u64 at 313 (offsets measured on la_a2)
    bd = bytearray(bd); ox = os.environ.get('ORIGIN')
    if ox: struct.pack_into('<ddd', bd, 289, *[float(v) for v in ox.split(',')])
    if os.environ.get('LINKTYPE'): bd[313:321] = int(os.environ['LINKTYPE']).to_bytes(8, 'little')
    return bytes(bd)
stubs, bodies, tab = remap(stubs), restamp(place(remap(bodies))), remap(tab)
CH = os.environ.get('CHAIN')   # chained second add on an output of this tool: CHAIN=prev1,prev2,shift   (shift = extra bytes before the insertion points: 0 = before old bodies, N2 = after them)
P1, P2 = (1542985, 1542986)
if CH:
    P1, P2, sh = [int(v) for v in CH.split(',')]   # offsets come from find_offsets(before), no manual shift
ed = wledit.Editor(before); pn = 'Partitions/' + pa; pt = ed.part(pn)
if not os.environ.get('BISECT_NOPART'): pt.replace(0, 0, stubs); pt.replace(OFF1, 0, bodies); pt.replace(OFF2, 0, tab)
# partition header words that mirror the other streams (counters): copy the witness values where before and witness headers differ at 14 (elements) etc.
hb = bytes(pt.hdr); hw = rvtw.Stream(w.openstream('Partitions/' + pw).read()).payload[:44]
print('partition header words before/witness:', struct.unpack_from('<11I', hb, 0)[2:], struct.unpack_from('<11I', hw, 0)[2:])
g = lambda s: rvtfmt.inflate_stream(olefile.OleFileIO(before).openstream(s).read())[1]
b_el, b_lt, b_in, b_hi = g('Global/ElemTable'), g('Global/Latest'), g('Global/DocumentIncrementTable'), g('Global/History')
el, lt, inc, hi = LB.instance_add(b_el, b_lt, b_in, b_hi, P1, P2, NEW1, NEW2, 1100, (3694359, 3694393), struct.unpack_from('<I', wg('Global/DocumentIncrementTable'), 3170)[0], wg('Global/History')[938:954])
if os.environ.get('BISECT_WGLOBALS'): el, lt, inc, hi = wg('Global/ElemTable'), wg('Global/Latest'), wg('Global/DocumentIncrementTable'), wg('Global/History')   # bisect: witness globals
import gzip
def regz(name, fn):
    ed.global_edit(name, fn)
ed.global_edit('Global/ElemTable', lambda raw: el); ed.global_edit('Global/Latest', lambda raw: lt)
ed.global_edit('Global/DocumentIncrementTable', lambda raw: inc); ed.global_edit('Global/History', lambda raw: hi)
if not os.environ.get('BISECT_NOPART'): pt.hdr_dn = 2   # element count in the partition header (+2 new elements)
if os.environ.get('BISECT_WMETA'):   # bisect: carry the save-bookkeeping streams (save counter etc.) from the witness
    import cfb
    wc = cfb.CFB(open(witness, 'rb').read())
    for n in ('BasicFileInfo', 'Contents', 'ProjectInformation'): ed.m.c.streams()[n].data = wc.streams()[n].data
if not os.environ.get('NO_RENAME'):   # bisect: Revit names the partition stream with a number that grows per save (23 -> 24 in the witness)
    pw2 = str(int(pa) + 1); import cfb as _cfb; _w = _cfb.write
    def _wr(c, dst, *a, **k):
        e = c.streams()['Partitions/' + pa]; e.name = pw2; nb = (pw2 + '\0').encode('utf-16le'); e.raw = nb + bytes(e.raw[len(nb):64]) + struct.pack('<H', len(nb)) + bytes(e.raw[66:]); return _w(c, dst, *a, **k)
    wledit.cfb.write = _wr
ed.save(out); print('saved', out, os.path.getsize(out))
