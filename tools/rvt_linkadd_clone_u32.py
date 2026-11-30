"""rvt_linkadd_clone_u32.py BEFORE OUT --inst ID --experimental [--new1 N --new2 N] [--clock T] [--guid HEX32]
Research prototype: clone the host's own link INSTANCE (ID) + companion (ID+1) in a Revit 2021-2023 file (u32 element ids, 28-byte ElemTable rows). NOT wired to a save path, NOT Revit-verified (c1x-rvtlink 2026-11-28).
Layout evidence: ~/demo-state/rvt-edit/linkadd-layout-2021-23.md. Writes a copy only; refuses (nothing written) on anything unexpected."""
import sys, os, struct, zlib, argparse, re, uuid, time
os.environ.setdefault('RVT_GEOM', '1')
for p in ('~/rvt-research', '~/rvt-research/write-lab', '~/src/rvt-extract/tools'): sys.path.insert(0, os.path.expanduser(p))
import olefile, rvtfmt, rvtw, wledit
import rvt_linkadd_build as LB, rvt_linkadd_u32 as U, rvt_incr_append as RI
class Refuse(Exception): pass
GZ = b'\x1f\x8b\x08\x00'; NEG = 0xffffffff
def cat(x):
    r = []; i = x.find(GZ)
    while i >= 0:
        d = zlib.decompressobj(31); r.append(d.decompress(x[i:])); i = x.find(GZ, i + 4)
    return b''.join(r)
def lists(j):
    p = 0; H = {}; R = {}; Z = {}
    while True:
        s = p; i, L = struct.unpack_from('<II', j, p); p += 8 + L; H[i] = (s, p + 4)
        if i == NEG: break
        p += 4
    o1 = p + 4; o2 = None
    for D in (R, Z):
        if D is Z: o2 = p + 4
        while True:
            p += 4; s = p; i = struct.unpack_from('<I', j, p)[0]; L, = struct.unpack_from('<I', j, p + 8); p += 12 + L; D[i] = (s, p + 4)
            if i == NEG: break
    return H, R, Z, o1, o2
_CNT = re.compile(rb'\x01\x00\x00\x00([0-9])\x00(\xf8\x76\xe1\xff)')       # Latest: second counter field (single digit), tag f876e1ff
def clone(before, out, inst, new1=None, new2=None, clock=None, guid=None, force=False, v23=False):
    if os.path.realpath(before) == os.path.realpath(out): raise Refuse('output equals input')
    if os.path.lexists(out) and not force: raise Refuse('output exists')
    sys.path.insert(0, os.path.expanduser('~/src/rvt-ballet'))
    from rvtballet import save as _save
    raw = open(before, 'rb').read(); bad = _save.source_damage(raw)
    if bad: raise Refuse('source already damaged (%d blocks)' % len(bad))
    f = olefile.OleFileIO(before); pa = [s[1] for s in f.listdir() if s[0] == 'Partitions']
    if len(pa) != 1: raise Refuse('expected exactly one partition stream, found %d' % len(pa))
    pa = pa[0]; part = cat(rvtw.Stream(f.openstream('Partitions/' + pa).read()).payload)
    if int.from_bytes(part[:8], 'little') < 2 ** 31 and int.from_bytes(part[8:12], 'little') < 4096: raise Refuse('8-byte id layout: use rvt_linkadd_clone.py')
    H, R, Z, O1, O2 = lists(part); I1, I2 = inst, inst + 1
    for k in (I1, I2):
        if not (k in H and k in R and k in Z): raise Refuse('record %d not in all of H, R, Z' % k)
    mx = max(i for i in H if i != NEG); N1 = new1 or mx + 1; N2 = new2 or N1 + 1
    if N1 in H or N2 in H or N1 == N2 or max(N1, N2) >= 2 ** 24 or min(N1, N2) <= mx and not (new1 or new2): raise Refuse('bad new ids')
    if N1 < mx or N2 < mx: raise Refuse('new ids must be above the current maximum %d' % mx)
    g = lambda s: rvtfmt.inflate_stream(f.openstream(s).read())[1]
    b_el, b_lt, b_in, b_hi = g('Global/ElemTable'), g('Global/Latest'), g('Global/DocumentIncrementTable'), g('Global/History')
    # Latest second counter (+1) and the same value into the instance body
    ms = list(_CNT.finditer(b_lt))
    if len(ms) != 1: raise Refuse('expected one Latest counter field, found %d' % len(ms))
    cv = int(chr(ms[0].group(1)[0])); 
    if cv >= 9: raise Refuse('counter would change digit count')
    ncv = cv + 1; lt = b_lt[:ms[0].start(1)] + str(ncv).encode() + b_lt[ms[0].start(1) + 1:]
    if v23 and not os.environ.get('RVT_V23_RESEARCH'): raise Refuse('--v23 is known BAD: the output does not open in Revit 2023 (CorruptModelException, VM job rbu23v 2026-11-30); the instance body differs from Revit at more places than the two insertions')
    if v23:   # 2023 (Revit-made la23 pair): first add creates a third Latest field (value 1): copy of the tag in front of the counter entry + 18 B entry
        st = ms[0].start(); e = ms[0].start(1) + 2
        if b_lt[st - 12:st - 8] != b'\x01\x00\x00\x00' or b_lt[st - 8:st - 4] != b'\x97\x9f\xf0\xff': raise Refuse('2023 Latest counter entry not recognised')
        lt = lt[:e] + b_lt[st - 16:st - 12] + bytes.fromhex('010000000db9f0ffffffffff0100000031 00'.replace(' ', '')) + lt[e:]
    cut = lambda D: part[D[I1][0]:D[I1][1]] + part[D[I2][0]:D[I2][1]]
    def remap(x):
        for o, n in ((I1, N1), (I2, N2)): x = x.replace(struct.pack('<I', o), struct.pack('<I', n))
        return x
    def rebuild(x):
        out_ = bytearray(); o = 0
        for k in range(2):
            L = struct.unpack_from('<I', x, o + 8)[0]; body = bytearray(x[o + 12:o + 12 + L])
            if k == 0:
                fs = [m for m in re.finditer(rb'\x01\x00\x00\x00([0-9])\x00', bytes(body))]
                if len(fs) != 1: raise Refuse('instance body holds %d counter fields (expected 1)' % len(fs))
                body[fs[0].start(1)] = ord(str(ncv))
                if v23: body[fs[0].start(1) + 2:fs[0].start(1) + 2] = bytes.fromhex('010000000db9f0ff0100000031 00'.replace(' ', ''))
                if v23:   # Revit 2023: body[10:14] 00000000 -> ffffffff + u16 0x0ba1 (lz23 a1/a2, la23: constant)
                    if bytes(body[10:14]) != b'\0\0\0\0': raise Refuse('2023 instance body offset 10 not zero')
                    body[10:14] = bytes.fromhex('ffffffffa10b')
            hd = bytearray(x[o:o + 12]); struct.pack_into('<I', hd, 4, zlib.adler32(bytes(body)) & 0xffffffff); struct.pack_into('<I', hd, 8, len(body))
            out_ += hd + body + struct.pack('<I', len(body)); o += 12 + L + 4
        if o != len(x): raise Refuse('record frame mismatch')
        return bytes(out_)
    stubs, bodies, tab = remap(cut(H)), rebuild(remap(cut(R))), remap(cut(Z))
    q = LB.derive_inc_value(b_in)
    el = U.elemtable_append_28(b_el, [(N1, q, q), (N2, q, NEG)])
    lt, h1 = U.latest_append_after_tail_u32(lt, I1, N1); lt, h2 = U.latest_append_after_tail_u32(lt, I2, N2)
    if (h1, h2) != (3, 1): raise Refuse('expected 3+1 id lists in Latest, got %d+%d' % (h1, h2))
    clock = int(time.time()) if clock is None else clock; guid = os.urandom(16) if guid is None else guid
    inc = RI.increment_append(b_in, 2, clock); hi = RI.history_append(b_hi, guid)
    ed = wledit.Editor(before); pn = 'Partitions/' + pa; pt = ed.part(pn)
    pt.replace(0, 0, stubs)
    k1, a1 = pt.locate(O1 + len(stubs))      # members already carry the H insert at 0 (joined coordinates shifted by len(stubs))
    if a1 == 0 and k1 > 0 and len(pt.mem[k1]['raw']) + len(bodies) > pt.LIMIT:
        # the R list starts a member whose first record is huge (2021: one 486 KB record spanning 4 members): Revit puts the new records alone in a NEW member before it (la21_added: 369 -> 370 members), the big record stays whole
        pt.add_member_after(k1 - 1); nm = pt.mem[k1]; nm['raw'][:] = bodies; nm['delta'] = len(bodies); nm['dirty'] = True
        pt.__dict__.setdefault('elog', []).append((O1, 0, len(bodies)))
    else: pt.replace(O1, 0, bodies)
    pt.replace(O2, 0, tab)
    ed.global_edit('Global/ElemTable', lambda r: el); ed.global_edit('Global/Latest', lambda r: lt)
    ed.global_edit('Global/DocumentIncrementTable', lambda r: inc); ed.global_edit('Global/History', lambda r: hi)
    pt.hdr_dn = 2
    import cfb as _cfb; _w = _cfb.write; pw2 = str(int(pa) + 1)
    def _wr(c, dst, *x, **k):
        e = c.streams()['Partitions/' + pa]; e.name = pw2; nb = (pw2 + '\0').encode('utf-16le'); e.raw = nb + bytes(e.raw[len(nb):64]) + struct.pack('<H', len(nb)) + bytes(e.raw[66:]); return _w(c, dst, *x, **k)
    wledit.cfb.write = _wr
    # BasicFileInfo: new document GUID (= the History entry) and the u32 counter word in front of it (+1)
    bfi = bytes(ed.m.c.streams()['BasicFileInfo'].data); U16 = lambda t: t.encode('utf-16le')
    gs = set(m.decode('utf-16le') for m in re.findall(rb'(?:[0-9a-f]\x00){8}-\x00(?:[0-9a-f]\x00){4}-\x00(?:[0-9a-f]\x00){4}-\x00(?:[0-9a-f]\x00){4}-\x00(?:[0-9a-f]\x00){12}', bfi)) - {'00000000-0000-0000-0000-000000000000'}
    if len(gs) != 1: raise Refuse('BasicFileInfo holds %d distinct document GUIDs' % len(gs))
    og = gs.pop(); ng = str(uuid.UUID(bytes_le=bytes(guid))); nb_ = bytearray(bfi.replace(U16(og), U16(ng))); pos = nb_.find(U16(ng))
    if pos < 8 or int.from_bytes(nb_[pos - 4:pos], 'little') != 36: raise Refuse('BasicFileInfo counter word not found')
    nb_[pos - 8:pos - 4] = (int.from_bytes(nb_[pos - 8:pos - 4], 'little') + 1).to_bytes(4, 'little')
    ed.m.c.streams()['BasicFileInfo'].data = bytes(nb_)
    ed.save(out + '.part'); os.replace(out + '.part', out); return N1, N2
if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('before'); ap.add_argument('out'); ap.add_argument('--inst', type=int, required=True)
    ap.add_argument('--new1', type=int); ap.add_argument('--new2', type=int); ap.add_argument('--clock', type=int); ap.add_argument('--guid'); ap.add_argument('--force', action='store_true'); ap.add_argument('--experimental', action='store_true'); ap.add_argument('--v23', action='store_true')
    a = ap.parse_args()
    if not a.experimental: sys.exit('REFUSED: research prototype, pass --experimental (output is NOT Revit-verified)')
    try: print('saved', a.out, 'new ids', *clone(a.before, a.out, a.inst, a.new1, a.new2, a.clock, bytes.fromhex(a.guid) if a.guid else None, a.force, a.v23))
    except Refuse as e: sys.exit('REFUSED: %s; nothing written' % e)
    except OSError as e: sys.exit('REFUSED: cannot read or write a file or not an OLE file (%s); nothing written' % e)
    except Exception as e: sys.exit('REFUSED: unsupported or unexpected file layout (%s: %s); nothing written' % (type(e).__name__, e))
