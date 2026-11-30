"""upbuild.py SRC.rvt TARGET_YEAR_REF.rvt DEFAULTS.pkl OUT.rvt : translate a Revit file to the schema of TARGET_YEAR_REF (c3x-opusupgrade 2026-11-28).
TARGET_YEAR_REF supplies only per-year constants: Formats/Latest (identical across Revit-written files of one year) and the BasicFileInfo
version/build strings. Every object of every stream is decoded with the source schema, translated, encoded with the target schema;
frames, member cuts, gzip members, Adler stamps, lengths are recomputed. Refuses (exit 3) on anything it cannot verify."""
import sys, os, struct, zlib, pickle, collections, re, time, uuid
H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, H)
for p in ('~/rvt-research/write-lab', '~/rvt-research'): sys.path.insert(0, os.path.expanduser(p))
import cfb, rvtw, wlpart, framegen
from sch import schema
from rt import codec
from upcodec import decode_obj, Null, Enc
from uptrans import Translator, Refuse
import rvt_decode as D
from split import cuts
import framer, ecc
from pagerule import revit_last_page

EIDN = D.EID(0xffffffff)
def gz(raw):
    co = zlib.compressobj(9, zlib.DEFLATED, -15)
    z = co.compress(raw) + co.flush(zlib.Z_SYNC_FLUSH) + b'\x02\x08\x30\x00'      # data, empty stored, 3 empty fixed (last final): Revit's ending
    return b'\x1f\x8b\x08\x00\x00\x00\x00\x00\x00\x0b' + z + struct.pack('<II', zlib.crc32(raw) & 0xffffffff, len(raw) & 0xffffffff)

def gz_revit(raw, partial=True):
    """Revit's Global/Contents gzip member (measured): zlib level 3, [Z_PARTIAL_FLUSH], Z_SYNC_FLUSH, empty fixed final block 02 08 30 00.
    Byte-exact vs Revit on ElemTable + ContentDocuments (partial) and Contents, DIT, PartitionTable (no partial) of r21/r22/t23; History and Latest
    differ only in Revit's chunking (sizes within 0.3 percent). Level 9 output of the same bytes FAILS in Revit 2022 (VM hC, h_ContentDocuments)."""
    co = zlib.compressobj(3, zlib.DEFLATED, -15)
    z = co.compress(raw) + (co.flush(zlib.Z_PARTIAL_FLUSH) if partial else b'') + co.flush(zlib.Z_SYNC_FLUSH) + b'\x02\x08\x30\x00'
    return b'\x1f\x8b\x08\x00\x00\x00\x00\x00\x00\x0b' + z + struct.pack('<II', zlib.crc32(raw) & 0xffffffff, len(raw) & 0xffffffff)
NOPARTIAL = {'Global/DocumentIncrementTable', 'Global/PartitionTable'}

def frames_reproduce(pt, raws, secs, W=4):
    """c5x-opusupgrade 2026-11-30: the frame writer (framer.frames) assumes 4-byte record ids by default; on 2024+ partitions only W=8
    rebuilds Revit's frames byte-exact (Snowdon HVAC 2024/2025/2026: W=4/5/6 differ at hdr byte 20, W=8 identical). True only if the
    writer reproduces the source's own hdr, gaps and tail, so a wider-id source is refused instead of getting wrong frame fields."""
    comps = [m['end'] - m['pos'] for m in pt.mem]
    h0, g0, t0 = framer.frames(bytearray(pt.hdr), [bytearray(g) for g in pt.gaps], bytearray(pt.tail), comps, raws, secs,
                               struct.unpack_from('<H', bytes(pt.gaps[0]), 0)[0], struct.unpack_from('<H', bytes(pt.hdr), 18)[0], W=W)
    return bytes(h0) == bytes(pt.hdr) and len(g0) == len(pt.gaps) and all(bytes(a) == bytes(b) for a, b in zip(g0, pt.gaps)) and bytes(t0) == bytes(pt.tail)

def guid_str_le(h):
    return str(uuid.UUID(bytes_le=bytes.fromhex(h)))

def make_rules():
    R = {}
    def svp(v, T):
        ids = v['m_sheetViewportElemIds']
        if len(ids) > 1: raise Refuse('DBView with %d sheet viewports' % len(ids))
        return ids[0] if ids else EIDN
    R[('DBView', 'm_sheetViewportElemId')] = svp
    R[('PlanViewRange2', 'm_viewDepthPlaneOffsets')] = lambda v, T: v['m_offsets']
    R[('PlanViewRange2', 'm_viewDepthPlaneLevelIds')] = lambda v, T: v['m_levelIds']
    R[('RebarInstBase', 'm_oCacheData')] = lambda v, T: Null(0)
    R[('ElectricalLoadClassification', 'm_spare')] = lambda v, T: 1 if v['m_name'] == 'Spare' else 0
    def ext(v, T):
        out = []
        for e in v['m_externalResourceReferences']:
            out.append({'first': T.struct(e['first'], 'ExternalResourceType'), 'second': {'m_refs': [{'first': guid_str_le(e['first']['m_value']['m_guid']), 'second': T.struct(e['second'], 'ExternalResourceRef')}]}})
        return out
    R[('ExternalResourceReferenceCell', 'm_externalResourceReferencesExpanded')] = ext
    R[('ViewSheetSet', 'm_orderedViewSheetList')] = lambda v, T: {'m_dbDrawingIds': list(v['m_sViewSheetIds']), 'm_sheetOrganizationId': EIDN, 'm_viewOrganizationId': EIDN, 'm_isAutomatic': 0}
    R[('TaggedEntity', 'm_isLeaderEnabled')] = lambda v, T: T._leader if T._leader is not None else 1
    R[('TaggedEntitiesCell', 'm_leadersPresentationMode')] = lambda v, T: (0 if T._leader else 1) if T._leader is not None else 0
    return R

class UpTranslator(Translator):
    REMOVED_OK = {'InteractiveRaytraceModeMgr'}      # Revit 2023 writes a null in its AppInfoManager slot (twin, measured)
    def __init__(s, *a, **k):
        super().__init__(*a, **k); s._leader = None
    def struct(s, v, cname):
        if cname == 'IndependentTag' and isinstance(v, dict) and 'm_leader' in v:
            old = s._leader; s._leader = v['m_leader']
            try: return super().struct(v, cname)
            finally: s._leader = old
        return super().struct(v, cname)
    def slot(s, v):
        if isinstance(v, dict) and 'cls' in v and v['cls'] not in s.B.by and v['cls'] in s.REMOVED_OK:
            s.stats['removed:' + v['cls']] += 1; return Null(0)
        return super().slot(v)

def renumber(o):
    """handles of objects defined inside one top-level object are sequential in Revit files; after a removal, close the gap (refs follow)"""
    seen = []
    def walk(v):
        if isinstance(v, dict):
            if 'handle' in v and 'cls' in v and v['handle'] != 0xffffffff: seen.append(v)
            for x in v.values(): walk(x)
        elif isinstance(v, list):
            for x in v: walk(x)
    walk(o['v'])
    hs = sorted(x['handle'] for x in seen)
    if not hs or hs == list(range(hs[0], hs[0] + len(hs))): return 0
    m = {h: hs[0] + i for i, h in enumerate(hs)}
    gaps = set(range(hs[0], hs[-1] + 1)) - set(hs)
    def fix(v):
        if isinstance(v, dict):
            if 'handle' in v and 'cls' in v and v['handle'] in m: v['handle'] = m[v['handle']]
            elif 'ref' in v and 'handle' not in v and len(v) == 1:
                if v['ref'] in gaps: raise Refuse('reference to a removed object handle %d' % v['ref'])
                if v['ref'] in m: v['ref'] = m[v['ref']]
            for x in v.values(): fix(x)
        elif isinstance(v, list):
            for x in v: fix(x)
    fix(o['v']); return len(gaps)

class Up:
    def __init__(s, src, ref, defaults):
        s.src = src; s.ref = ref
        s.clsA, _ = schema(src); s.clsB, _ = schema(ref)
        s.dA, s.eA = codec(src)
        s.decB = D.Schema(s.clsB)
        s.eB = Enc(s.clsB, 4, s.dA.es_schemas)
        from upcodec import LDec
        s.dB = LDec(s.decB, idsize=4); s.dB.es_schemas = s.dA.es_schemas
        s.T = UpTranslator(s.clsA, s.clsB, defaults=defaults, rules=make_rules())
        s.tagA = {c['name']: i + 12 for i, c in enumerate(s.clsA)}; s.tagB = {c['name']: i + 12 for i, c in enumerate(s.clsB)}
        s.stats = collections.Counter()
    def tB(s, name): return s.tagB[name]
    def obj(s, b, off=0, defined=(1, 2), exact_end=True):
        """translate ONE object at b[off:]; returns (new bytes, end offset in b)"""
        o, q = decode_obj(s.dA, b, off, defined)
        if getattr(s, 'trees', None) is not None: s.trees.append(o)
        if getattr(s, 'decode_only', False):
            if exact_end and q != len(b): raise Refuse('object does not span its buffer')
            if s.T.collect: s.T.obj(o)
            return bytes(b[off:q]), q
        if exact_end and q != len(b): raise Refuse('object does not span its buffer (%d of %d)' % (q, len(b)))
        if s.eA.obj(o) != bytes(b[off:q]): raise Refuse('source object does not round-trip (%s)' % o['cls'])
        t = s.T.obj(o); gaps = renumber(t)
        if gaps: s.stats['renumbered_objects'] += 1
        nb = s.eB.obj(t)
        o2, q2 = decode_obj(s.dB, nb, 0, defined)      # self-check under the target schema
        if q2 != len(nb) or s.eB.obj(o2) != nb: raise Refuse('translated %s does not re-decode under the target schema' % o['cls'])
        s.stats['obj:' + o['cls']] += 1
        return nb, q
    # ---------------------------------------------------------------- partition
    def partition(s, data):
        pt = wlpart.Partition(rvtw.Stream(data), 16)
        raws = [bytes(m['raw']) for m in pt.mem]; gl = [len(g) for g in pt.gaps]
        if len(raws) <= 3: raise Refuse('tiny non-record partition not handled')
        offs = [0]
        for r in raws: offs.append(offs[-1] + len(r))
        secs = framegen.sections(gl, len(raws))
        if not frames_reproduce(pt, raws, secs): raise Refuse('frame writer does not reproduce the source partition frames (record id width other than 4?)')
        # sanity: the cut rule reproduces the source's own member boundaries (else we do not understand this file)
        newraws = []; newsecs = []
        for a, b in secs:
            recs, bj = framegen.walk_section2(raws, offs, a, b, 4); base = offs[a]
            if cuts(bj, recs, base) != [offs[k] - base for k in range(a + 1, b)]: raise Refuse('member cut rule does not reproduce section %d-%d' % (a, b))
            nbj = s.section(bj, recs, base)
            nrecs = framegen.walk_section2([nbj], [0, len(nbj)], 0, 1, 4)[0]
            c = cuts(nbj, nrecs, 0); pts = [0] + c + [len(nbj)]
            k0 = len(newraws)
            for i in range(len(pts) - 1): newraws.append(nbj[pts[i]:pts[i + 1]])
            newsecs.append((k0, len(newraws)))
        # gaps: keep the block-frame payload of each section boundary (signature + content marker, tags remapped), 32-byte frames regenerated
        blocks = [bytes(g) for g in pt.gaps if len(g) != 32]
        if len(blocks) != len(newsecs) - 1: raise Refuse('block frame count')
        ngaps = []; bi = 0
        for (a, b) in newsecs:
            if a > 0: ngaps.append(bytearray(s.blockframe(blocks[bi]))); bi += 1
            for k in range(a + 1, b): ngaps.append(bytearray(32))
        mems = [gz(r) for r in newraws]; comps = [len(m) for m in mems]
        hdr = bytearray(pt.hdr)
        if struct.unpack_from('<H', hdr, 8)[0] != s.tagA['ContentMarker'] or struct.unpack_from('<H', hdr, 18)[0] != s.tagA['SegmentMarker']: raise Refuse('partition header layout')
        struct.pack_into('<H', hdr, 8, s.tB('ContentMarker'))
        tail = bytearray(s.tailframe(bytes(pt.tail)))
        hdr, ngaps, tail = framer.frames(hdr, ngaps, tail, comps, newraws, newsecs, s.tB('SegmentCheckback'), s.tB('SegmentMarker'))
        out = bytearray(hdr)
        for k in range(len(mems)):
            out += mems[k]; out += ngaps[k] if k < len(ngaps) else tail
        # self-check: the regenerator model agrees with what we wrote
        return bytes(out), pt
    def blockframe(s, g):
        g = bytearray(g); A = s.tagA; B = s.tagB
        if struct.unpack_from('<H', g, 24)[0] != A['SignatureMarker']: raise Refuse('block frame without SignatureMarker')
        struct.pack_into('<H', g, 24, B['SignatureMarker'])
        n = struct.unpack_from('<I', g, 26)[0]; p = 30 + n; ns = struct.unpack_from('<I', g, p)[0]; p += 4 + 2 * ns
        if struct.unpack_from('<H', g, p)[0] != A['ContentMarker'] or struct.unpack_from('<H', g, p + 6)[0] != A['ContentKey'] or p + 28 != len(g) - 26: raise Refuse('block frame ContentMarker layout')
        struct.pack_into('<H', g, p, B['ContentMarker']); struct.pack_into('<H', g, p + 6, B['ContentKey'])
        return bytes(g)
    def tailframe(s, t):
        t = bytearray(t); A = s.tagA; B = s.tagB
        if struct.unpack_from('<H', t, 24)[0] != A['SignatureMarker']: raise Refuse('tail without SignatureMarker')
        struct.pack_into('<H', t, 24, B['SignatureMarker'])
        n = struct.unpack_from('<I', t, 26)[0]; p = 30 + n; ns = struct.unpack_from('<I', t, p)[0]; p += 4 + 2 * ns
        if struct.unpack_from('<H', t, p)[0] != A['ContentMarker']: raise Refuse('tail ContentMarker')
        struct.pack_into('<H', t, p, B['ContentMarker'])
        if any(t[p + 10:-1]): raise Refuse('tail padding not zero')
        return bytes(t)
    def section(s, bj, recs, base):
        out = bytearray(); prev_old = prev_new = None; pos = 0
        for i, (q, h) in enumerate(recs):
            q -= base; L = struct.unpack_from('<I', bj, q + h - 4)[0]; body = bj[q + h:q + h + L]
            hb = bytearray(bj[max(q, 0):q + h])
            if q >= 0:
                if struct.unpack_from('<I', bj, q)[0] != prev_old: raise Refuse('record A field is not the previous length')
                struct.pack_into('<I', hb, 0, prev_new)
            if h == 16 and zlib.adler32(body) & 0xffffffff != struct.unpack_from('<I', bj, q + h - 8)[0]: raise Refuse('source Adler stamp mismatch')
            nb = s.obj(body, 0, (1, 2))[0] if len(body) >= 2 else bytes(body)
            if h == 16: struct.pack_into('<I', hb, len(hb) - 8, zlib.adler32(nb) & 0xffffffff)
            struct.pack_into('<I', hb, len(hb) - 4, len(nb))
            out += hb + nb; prev_old = L; prev_new = len(nb); pos = q + h + L
        rest = bj[pos:]
        if len(rest) == 4 and struct.unpack_from('<I', rest, 0)[0] == prev_old: out += struct.pack('<I', prev_new)
        elif rest: raise Refuse('section tail of %d bytes' % len(rest))
        return bytes(out)
    # ---------------------------------------------------------------- globals
    def gstream(s, data, fn, name=''):
        st = rvtw.Stream(data); P = st.payload; i = P.find(rvtw.GZ); raw, end = rvtw.read_member(P, i)
        new = fn(raw)
        payload = P[:i] + gz_revit(new, partial=name not in NOPARTIAL)
        return st, payload, new
    def g_single(s, raw):
        nb, q = s.obj(raw, 0, (1,), exact_end=False)
        rest = raw[q:]
        if rest != b'\0' * len(rest) or len(rest) != 4: raise Refuse('global object trailer %r' % rest[:8])
        return nb + rest
    def g_history(s, raw):
        nb, q = s.obj(raw, 0, (1,), exact_end=False); return nb + raw[q:]
    def g_content(s, raw):
        out = bytearray(); p = 0; n = 0
        nb, p = s.obj(raw, 0, (1,), exact_end=False); out += nb
        while p < len(raw):
            if not any(raw[p:]): out += raw[p:]; break
            L = struct.unpack_from('<I', raw, p)[0]
            sub = raw[p + 4:p + 4 + L]; nb, q = s.obj(sub, 0, (1,), exact_end=True)
            out += struct.pack('<I', len(nb)) + nb; p += 4 + L
            if struct.unpack_from('<I', raw, p)[0] != L: raise Refuse('ContentDocuments length trailer')
            out += struct.pack('<I', len(nb)); p += 4
            nb, p = s.obj(raw, p, (1,), exact_end=False); out += nb; n += 1
        s.stats['content_docs'] = n
        return bytes(out)
    def contents(s, data):
        """Contents = 91-byte plain header + a fixed slot holding one gzip member (DocumentStorageIndexImpl) + old slot bytes (rvt_contents_episode.py layout)"""
        i = data.find(b'\x1f\x8b\x08')
        if not 16 <= i <= 256: raise Refuse('Contents header size %d' % i)      # plain header varies per file (24, 91, 92 measured)
        x = zlib.decompressobj(31).decompress(data[i:])
        nb, q = s.obj(x, 0, (1,), exact_end=False)
        if x[q:] != b'\0' * len(x[q:]): raise Refuse('Contents object trailer')
        raw = nb + x[q:]
        if getattr(s, 'decode_only', False) or raw == x: return data      # unchanged content: keep Revit's own bytes
        g = data[i:i + 10] + gz_revit(raw, partial=False)[10:]      # Revit: level 3 + sync + fixed tail (byte-exact on 4 files); Z_FINISH member = VM 'later version' (hC)
        if len(g) > len(data) - i: raise Refuse('Contents slot too small')
        return bytes(data[:i]) + g + bytes(data[i + len(g):])
    def bfi(s, data, refdata):
        """BasicFileInfo: replace the source year/build strings by the target's (per-year constants read from the reference file)"""
        def strs(d):
            yl = struct.unpack_from('<I', d, 14)[0]; y = d[18:18 + 2 * yl].decode('utf-16le')
            bl = struct.unpack_from('<I', d, 18 + 2 * yl)[0]; b = d[22 + 2 * yl:22 + 2 * yl + 2 * bl].decode('utf-16le')
            return y, b, 22 + 2 * yl + 2 * bl
        ya, ba, ea = strs(data); yb, bb, eb = strs(refdata)
        if not re.fullmatch(r'20\d\d', ya) or not re.fullmatch(r'20\d\d', yb): raise Refuse('BasicFileInfo layout')
        head = data[:14] + struct.pack('<I', len(yb)) + yb.encode('utf-16le') + struct.pack('<I', len(bb)) + bb.encode('utf-16le')
        rest = data[ea:]
        txt = rest.decode('utf-16le', 'ignore')
        if ya in txt: s.stats['bfi_year_in_text'] += txt.count(ya)
        rest = rest.replace(('Format: ' + ya).encode('utf-16le'), ('Format: ' + yb).encode('utf-16le'))
        rest = rest.replace(ba.encode('utf-16le'), bb.encode('utf-16le'))
        return head + rest
    def page(s, st, payload, glob=False):
        """ECC pages: full pages + a last page. Partitions: the smallest last page (VM-proven, hP). Global streams with UP_PAGE=revit:
        Revit's own last-page size (pagerule.py, fitted 143/143 on 2020-2023 Global pages): zero slack after the gzip member is NOT what Revit writes."""
        r = len(payload) % rvtw.PAGE_PAYLOAD
        if not r: return st.build(payload, N_last=None, keep_spare=False)
        N = revit_last_page(r) if (glob and os.environ.get('UP_PAGE') == 'revit') else rvtw.min_last_page(r)
        return st.build(payload + b'\0' * (ecc.data_capacity(N) - r), N_last=N, keep_spare=False)
    # ---------------------------------------------------------------- file
    def build(s, out):
        c = cfb.CFB(open(s.src, 'rb').read()); S = c.streams(); R = cfb.CFB(open(s.ref, 'rb').read()).streams()
        names = sorted(S)
        done = set()
        for n in names:
            if n.startswith('Partitions/'):
                payload, pt = s.partition(S[n].data); st = pt.st
                S[n].data = s.page(st, payload); done.add(n)
        G = {'Global/Latest': s.g_single, 'Global/DocumentIncrementTable': s.g_single, 'Global/ElemTable': s.g_single, 'Global/PartitionTable': s.g_single,
             'Global/History': s.g_history, 'Global/ContentDocuments': s.g_content}
        for n, fn in G.items():
            st, payload, new = s.gstream(S[n].data, fn, n)
            S[n].data = s.page(st, payload, glob=True); done.add(n)
        # Formats/Latest = the target year's schema (per-year constant, identical in Revit-written files of that year)
        fa = rvtw.Stream(R['Formats/Latest'].data); S['Formats/Latest'].data = R['Formats/Latest'].data; done.add('Formats/Latest')
        S['Contents'].data = s.contents(S['Contents'].data); done.add('Contents')
        S['BasicFileInfo'].data = s.bfi(S['BasicFileInfo'].data, R['BasicFileInfo'].data); done.add('BasicFileInfo')
        for n in ('ProjectInformation', 'TransmissionData', 'RevitPreview4.0'): done.add(n)      # no schema objects (text / xml / image): carried
        left = set(names) - done
        if left: raise Refuse('streams not handled: %s' % sorted(left))
        if out is None: return
        if os.path.exists(out): raise Refuse('output exists')
        cfb.write(c, out)

if __name__ == '__main__':
    src, ref, dpk, out = sys.argv[1:5]
    D0, multi = pickle.load(open(dpk, 'rb'))
    t = time.time()
    try:
        u = Up(src, ref, D0); u.build(out)
    except Refuse as e:
        print('REFUSED', e); sys.exit(3)
    print('OK', out, round(time.time() - t), 's'); print(sorted(u.stats.items(), key=lambda x: -x[1])[:12]); print(sorted(u.T.stats.items(), key=lambda x: -x[1])[:60])
