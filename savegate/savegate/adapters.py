"""Format adapters: sniff version, snapshot (key -> comparable) for the verify diff, structural validate.
A snapshot key present in the source and output must be equal unless the manifest lists it as modified."""
import os, sys, re, hashlib
from .errors import UnsupportedVersion, VerifyFailed

DWG_WRITABLE = ('AC1015', 'AC1018', 'AC1024', 'AC1027', 'AC1032')
RVT_MEMBER_MAX = 131088            # partition member ceiling measured on real 2024/2026 files; research may widen it per run (c5x-rvtwrite2)
RVT_MEMBER_MAX_BY_YEAR = {'2017': 235174, '2018': 257366}   # largest partition member seen in real files of that year (local corpus; c5x-rvtwrite2); other years use RVT_MEMBER_MAX
RVT_WRITABLE = ('2024', '2025', '2026')      # write-lab verified years; extend only with oracle evidence (2025: HVAC move, rotate, Mark opened in Revit 2025, c3x-rvtsave 2026-11-07)
RVT_CONTENTS_LAYOUT = {'2020': 26, '2021': 26, '2022': 26, '2023': 26, '2024': 27}   # Contents byte 4 per year (2025/2026 = 28 by default); 2020 measured on a real sample (c7x-opusyears), 2021-2023 expected 26, re-measure before enabling a year
RVT_RECORD_SIZES = {'2020': {12}, '2021': {12}, '2022': {12}, '2023': {12}}   # partition record header size per year (2024+ = {16}); measured {12} on 11 Autodesk 2020-2023 samples (c7x-opusyears)


def _h(b): return hashlib.sha1(b).hexdigest()


class RawAdapter:
    """no format knowledge: the whole file is one object (tests, unknown formats are refused by pick_adapter)"""
    name = 'raw'
    def sniff(self, buf): return 'raw'
    def snapshot(self, buf): return {'file': _h(buf)}
    def validate(self, buf):
        if not buf: raise VerifyFailed('empty output')
        return 'ok'


def _model_dropped_anon(ms, mo, h):
    """an anonymous *U/*E block that nothing references any more (its last INSERT was erased) is dropped by the model (as AutoCAD does on load): the block
    record is still in the file, it just no longer shows in the block list; that is not a rename"""
    n = ms.blocks.get(h)
    return h not in mo.blocks and isinstance(n, str) and n.upper().startswith(('*U', '*E'))


def _bn(m, v):
    """_plain for a block name; on AC1015 all paper space blocks are plain '*Paper_Space' in the file and the model numbers the non-active ones (1, 2, ..) depending on which layout owns entmode-1 entities, so those digits are not a rename (erasing the last paper-space entity changes the active one)"""
    v = _plain(v)
    if getattr(m, 'version', None) == 'AC1015' and isinstance(v, str) and v.lower().startswith('*paper_space'): v = '*Paper_Space'
    return v


def _plain(v):
    """repr with the model's duplicate-name suffix '~<handle>' removed (two anonymous '*D' blocks are told apart by the model only while both exist)."""
    return re.sub(r"(\*[A-Za-z]+)~[0-9a-f]+", r"\1", repr(v) if not isinstance(v, str) else v)


_DWG_NAMES = {'AC1006': 'R10', 'AC1009': 'R11/R12', 'AC1012': 'R13', 'AC1014': 'R14', 'AC1015': '2000', 'AC1018': '2004', 'AC1021': '2007', 'AC1024': '2010', 'AC1027': '2013', 'AC1032': '2018+'}
_SUBENT = {2, 6, 10, 11, 12, 13, 14, 15}   # ATTRIB, SEQEND, VERTEX kinds


_CRC = []
def _crc16(data, seed=0):
    if not _CRC:
        import dwgfmt
        _CRC.append(_crc16_fn(dwgfmt))
    return _CRC[0](data, seed)


def _crc16_fn(dwgfmt):
    """native crc16 (dwgscene_fast, optional: env SAVEGATE_DWGFAST_DIR) when it agrees with the library's pure-python one on a probe, else the library's"""
    try:
        d = os.environ.get('SAVEGATE_DWGFAST_DIR')
        if d and d not in sys.path: sys.path.insert(0, d)
        import dwgscene_fast
        probe = bytes(range(256)) * 5
        for seed in (0, 0xC0C1):
            if dwgscene_fast.crc16(probe, seed) != dwgfmt.crc16(probe, seed): return dwgfmt.crc16
        return dwgscene_fast.crc16
    except Exception: return dwgfmt.crc16


def _preview_same_modulo_offsets(a, b):
    """AcDb:Preview source a vs output b: equal except the absolute file offsets of the image records, all shifted by the SAME delta (the writer re-points them when the section moves, e.g. an output that shrank). Layout: sentinel(16) size(4) count(1) then count x (code(1) start(4) size(4))."""
    import struct as st
    try:
        if len(a) != len(b) or len(a) < 21 or a[:21] != b[:21]: return False
        cnt = a[20]
        if cnt > 8 or 21 + 9 * cnt > len(a): return False
        deltas = set(); end = 21 + 9 * cnt
        for i in range(cnt):
            o = 21 + 9 * i
            if a[o] != b[o] or a[o + 5:o + 9] != b[o + 5:o + 9]: return False
            deltas.add(st.unpack_from('<i', b, o + 1)[0] - st.unpack_from('<i', a, o + 1)[0])
        return len(deltas) == 1 and a[end:] == b[end:]
    except Exception:
        return False


class DwgAdapter:
    name = 'dwg'
    _dmg_memo = {}
    def __init__(self, lib=None):
        lib = lib or os.environ.get('SAVEGATE_DWG_LIB') or os.path.expanduser('~/dwg-write')
        self.owners = {}; self.bheaders = {}; self.dimobjs = {}; self.blockhs = set()
        if lib not in sys.path: sys.path.insert(0, lib)

    def sniff(self, buf):
        v = buf[:6].decode('ascii', 'replace')
        if not re.fullmatch(r'AC10\d\d', v): return None
        if v not in DWG_WRITABLE:
            raise UnsupportedVersion('DWG %s (%s) cannot be saved: writable versions are %s. The file was not touched; export a copy as DXF or '
                                     'Save As one of the writable versions instead.' % (v, _DWG_NAMES.get(v, 'unknown'), ', '.join('%s (%s)' % (w, _DWG_NAMES[w]) for w in DWG_WRITABLE)))
        return v

    def _snap(self, m, same):
        out = {}
        ent_handles = set()
        for blk, e in m.entities():
            out['ent:%x' % e['handle']] = hashlib.blake2b((repr(sorted((k, _plain(v)) for k, v in e.items())) + '|' + _plain(blk)).encode(), digest_size=12).digest()
            ent_handles.add(e['handle']); self.owners[e['handle']] = e.get('owner')
            if str(e.get('kind', '')).startswith(('INSERT', 'MINSERT')) and isinstance(e.get('block_handle'), int): self.bheaders[e['handle']] = e['block_handle']
        self.blockhs |= set(getattr(m, 'blocks', {}))   # block records own entities but are not entities: declaring one must not excuse all its entities
        dimblk = {e['block_ref']: e['handle'] for blk, e in m.entities() if e.get('block_ref', '').startswith('*D')} if hasattr(m, 'entities') else {}
        self.dims = getattr(self, 'dims', set()) | set(dimblk.values())
        bhmap = {e['handle']: e.get('block_handle') for blk, e in m.entities() if e.get('block_ref', '').startswith('*D')} if dimblk else {}
        for bn, dh in dimblk.items():   # the anonymous block's own objects: BLOCK_HEADER, BLOCK, ENDBLK (adjacent handles)
            bh = bhmap.get(dh)
            if isinstance(bh, int):
                self.dimobjs[dh] = {'obj:%x' % x for x in range(bh, bh + 4) if x in m.objs and (x == bh or m.objs[x].type in (4, 5))}
        if dimblk:   # geometry of a dimension's anonymous block belongs to the dimension
            for blk, e in m.entities():
                if blk in dimblk and e['handle'] != dimblk[blk]: self.owners[e['handle']] = dimblk[blk]
        for h, o in m.objs.items():
            if h not in ent_handles:
                out['obj:%x' % h] = _h(o.raw)
                if o.type in _SUBENT and h not in self.owners:   # vertex / SEQEND / ATTRIB not emitted as entities (fast path skips): still owned by their parent
                    try:
                        par = [v for c, v in __import__('dwgmodel').owner_and_layer(o) if c == 4]
                        if par: self.owners[h] = par[0]
                    except Exception: pass
        for k, v in m.header().items():
            out['hdr:%s' % k] = repr(v)
        out['meta:version'] = m.version
        return out

    def snapshot_pair(self, src, out):
        """Fast path for verify: objects whose raw bytes are identical in source and output cannot differ when decoded
        (any cross-object change shows in the raw bytes of the object that changed), so only the others are decoded."""
        import dwgmodel as M
        ms, mo = M.Model(src), M.Model(out); self._pair = (ms, mo); self._srcbuf = bytes(src)
        same = {h for h, o in ms.objs.items() if h in mo.objs and mo.objs[h].raw == o.raw and mo.objs[h].type == o.type}
        saved = (dict(M.ENT_DECODERS), dict(M.CLASS_DECODERS), M._proxy_entity)
        def guard(f):
            def g(o, *a, **k):
                if o.handle in same: raise _Skip()
                return f(o, *a, **k)
            return g
        class _Skip(Exception): pass
        try:
            for d in (M.ENT_DECODERS, M.CLASS_DECODERS):
                for k in list(d): d[k] = guard(d[k])
            M._proxy_entity = guard(saved[2])
            snaps = [self._snap(m, same) for m in (ms, mo)]
        finally:
            M.ENT_DECODERS.clear(); M.ENT_DECODERS.update(saved[0]); M.CLASS_DECODERS.clear(); M.CLASS_DECODERS.update(saved[1]); M._proxy_entity = saved[2]
        return snaps

    def snapshot(self, buf):
        import dwgmodel
        return self._snap(dwgmodel.Model(buf), set())

    def expand(self, manifest):
        """handles (ints) in the manifest mean entity + object keys; structural side effects of add/delete
        (header HANDSEED, owner block table/object lists) are tolerated: the entity keys remain strict."""
        mod = set(); 
        for k in manifest.get('modified', ()):
            mod |= {k} if isinstance(k, str) else {'ent:%x' % k, 'obj:%x' % k}
        add = set(); dele = set()
        for k in manifest.get('added', ()):
            add |= {k} if isinstance(k, str) else {'ent:%x' % k, 'obj:%x' % k}
        for k in manifest.get('deleted', ()):
            dele |= {k} if isinstance(k, str) else {'ent:%x' % k, 'obj:%x' % k}
        return mod, add, dele


    def extra_checks(self, manifest):
        """Structural objects tolerated as side effects (block records, BLOCK/ENDBLK, tables) must keep their identity: a changed
        BLOCK/ENDBLK object is never a legitimate side effect (they are only added/removed with a dimension), and a changed BLOCK_HEADER
        must keep its decoded name (bit flip in a block name renames the block under its INSERTs; found by c8-perf gatepower 2026-10-30)."""
        pair = getattr(self, '_pair', None)
        if not pair: return
        ms, mo = pair; bad = []
        for h, o in ms.objs.items():
            p = mo.objs.get(h)
            if p is None or p.raw == o.raw: continue
            if o.type in (4, 5): bad.append(('struct_changed', 'obj:%x' % h))
            elif o.type == 49 and _bn(ms, ms.blocks.get(h)) != _bn(mo, mo.blocks.get(h)) and not _model_dropped_anon(ms, mo, h): bad.append(('block_renamed', 'obj:%x' % h))
        for h, n in ms.blocks.items():
            if h in mo.blocks and _bn(mo, mo.blocks[h]) != _bn(ms, n) and ('block_renamed', 'obj:%x' % h) not in bad: bad.append(('block_renamed', 'obj:%x' % h))
        # 'must_delete': handles the caller explicitly asked to erase (as opposed to 'deleted', which also lists side effects that are only tolerated, e.g. the hidden content of a
        # dynamic-block instance whose last INSERT was erased): they must be gone from the output's object map (an object that was not erased is identical in both snapshots)
        for k in manifest.get('must_delete', ()):
            if isinstance(k, int) and k in mo.objs: bad.append(('delete_not_applied', 'obj:%x' % k))
        # a block record that stops being listed turns every entity it owns into an orphan that no reader walks (entities silently vanish; c8-perf 2026-10-30):
        # allowed only for a declared deletion (a dimension's anonymous block) or when it was never a block of the source
        mod, add, dele = self.expand(manifest); ok = dele | self.side_effects(manifest)
        for h in ms.blocks:
            if h not in mo.blocks and 'obj:%x' % h not in ok: bad.append(('block_unlisted', 'obj:%x' % h))
        return bad

    # structural objects/header vars that legitimately change with add/delete/edit
    def side_effects(self, manifest):
        se = set()
        # owned sub-entities (POLYLINE vertices, SEQEND, INSERT attributes) belong to the declared entity
        decl = {k for kind in ('modified', 'added', 'deleted') for k in manifest.get(kind, ()) if isinstance(k, int)}
        for h, o in self.owners.items():
            if o in decl and o not in self.blockhs: se |= {'ent:%x' % h, 'obj:%x' % h}
        for k in list(manifest.get('added', ())) + list(manifest.get('deleted', ())):
            if isinstance(k, int):
                se.add('hdr:HANDSEED')
                if k in self.bheaders: se.add('obj:%x' % self.bheaders[k])   # INSERT: the block record keeps the list of its inserts
                if k in getattr(self, 'dims', ()): se |= {'obj:1'} | self.dimobjs.get(k, set())   # adding/removing a dimension adds/removes its anonymous block: BLOCK_CONTROL object list
                if self.owners.get(k) is not None: se.add('obj:%x' % self.owners[k])
        return se

    @staticmethod
    def _section_crc_errors(buf, d):
        """header-variables and classes sections carry their own CRC16 (sentinel, size, [4 bytes in 2010+], data, crc); a damaged class table changes which
        entities exist while every object CRC still passes (c4x-perf item 74: duplicated 8 bytes in AcDb:Classes of an AC1027 file dropped an entity)"""
        import struct, dwgload, dwgfmt
        out = []
        if d['version'] == 'AC1015':
            h = dwgfmt.read_r13_r2000(buf)
            for loc in h['locators'][:2]:
                _, c_ok, s_ok = dwgfmt.section_r13_r2000(buf, loc)
                if not (c_ok and s_ok): out.append('R2000 section %d checksum/sentinel mismatch' % loc[0])
            return out
        for n in ('AcDb:Header', 'AcDb:Classes'):
            sec = dwgload.section(buf, d['info'], n)
            if len(sec) < 40: out.append('%s section truncated' % n); continue
            sz = struct.unpack_from('<I', sec, 16)[0]
            ok = False
            for ex in (0, 4):
                p = 20 + ex + sz
                if p + 2 <= len(sec) and _crc16(sec[16:p], 0xC0C1) == struct.unpack_from('<H', sec, p)[0]: ok = True; break
            if not ok: out.append('%s section CRC mismatch' % n)
        return out

    def source_damage(self, buf):
        """problems in the SOURCE bytes the reader tolerates but the writer would carry over: object-map checksum, per-object CRC16 (seed 0xC0C1,
        stored after every object, also inside the R2004+ decompressed stream). [] = nothing found. A file the reader cannot even load raises
        (the gate then refuses the open). c4x-perf item 72: 0 false positives on 54 clean local files; flagged 90%+ of random byte flips/zero runs."""
        import dwgload, dwgfmt
        key = (len(buf), hashlib.blake2b(buf, digest_size=16).digest())      # same bytes are checked once per process (45 MB file: ~16 s)
        hit = DwgAdapter._dmg_memo.get(key)
        if hit is not None: return list(hit)
        d = dwgload.load(bytes(buf)); errs = []
        if not d.get('omap_ok', True): errs.append('object map checksum mismatch')
        errs += self._section_crc_errors(buf, d)
        bad = 0; first = None
        for h, o in d['objects'].items():
            r = o.raw
            if len(r) < 4 or _crc16(r[:-2], 0xC0C1) != (r[-2] | (r[-1] << 8)):
                bad += 1; first = h if first is None else first
        if bad: errs.append('%d object(s) fail their CRC16 (first handle %x)' % (bad, first))
        DwgAdapter._dmg_memo = {key: tuple(errs)}
        return errs

    @staticmethod
    def _header_section(buf, objs, ver):
        """(section bytes, HANDSEED byte range, crc byte range) of the header-variables section"""
        import struct, dwgload, dwgfmt, dwgedit
        if ver == 'AC1015':
            _, s0, z0 = dwgfmt.read_r13_r2000(buf)['locators'][0]; sec = bytearray(buf[s0:s0 + z0]); start = 160; exs = (0,)
        else:
            sec = bytearray(dwgload.section(buf, dwgfmt.r2004_open(buf), 'AcDb:Header')); start = 0; exs = (0, 4)
        r = dwgedit.find_seed(sec, max(objs), objs, follow=ver in ('AC1015', 'AC1018'), start=start, ver=None if ver == 'AC1015' else ver)
        if r is None: return None
        sz = struct.unpack_from('<I', sec, 16)[0]; crc = None
        for ex in exs:
            q = 20 + ex + sz
            if q + 2 <= len(sec) and _crc16(bytes(sec[16:q]), 0xC0C1) == struct.unpack_from('<H', sec, q)[0]: crc = (q, q + 2); break
        return sec, (r[0] // 8, r[1] // 8 + 2), crc, (r[0], r[1])

    def _src_vertex_mismatch(self):
        """handles of polyline vertices whose colour differs from their polyline in the SOURCE (cached per snapshot pair)"""
        pr = getattr(self, '_pair', None)
        if pr is None: return frozenset()
        c = getattr(self, '_vm_cache', None)
        if c is not None and c[0] is pr: return c[1]
        ents = {e['handle']: e for _, e in pr[0].entities()}
        bad = frozenset(h for h, e in ents.items() if str(e.get('kind', '')).startswith('VERTEX') and ents.get(e.get('owner')) is not None and ents[e['owner']].get('color') != e.get('color'))
        self._vm_cache = (pr, bad); return bad

    def validate(self, buf):
        import dwgmodel
        m = dwgmodel.Model(buf)
        if m.version not in DWG_WRITABLE: raise VerifyFailed('output version %s' % m.version)
        hs = m.header().get('HANDSEED')
        if isinstance(hs, (tuple, list)) and len(hs) == 2 and isinstance(hs[1], int): hs = hs[1]      # the reader returns (handle code, value): the int check below never ran before (stale seed accepted)
        if isinstance(hs, int) and m.objs and hs <= max(m.objs):
            raise VerifyFailed('HANDSEED %x not above the highest handle %x' % (hs, max(m.objs)))
        # rule learned from the AutoCAD oracle (AUDIT 'color != owner's'): polyline vertices carry the owner's colour
        ents = {e['handle']: e for _, e in m.entities()}
        for h, e in ents.items():
            if str(e.get('kind', '')).startswith('VERTEX'):
                o = ents.get(e.get('owner'))
                if o is not None and o.get('color') != e.get('color') and h not in self._src_vertex_mismatch():       # a mismatch the SOURCE already has is not caused by this save (it used to make the whole drawing unsaveable)
                    raise VerifyFailed('vertex %x colour %r differs from its polyline %x colour %r (AutoCAD AUDIT would repair)' % (h, e.get('color'), e['owner'], o.get('color')))
        # header variables: every byte of the section except the HANDSEED field (and the CRC that follows from it) must equal the source (c4x-perf item 88:
        # random bit flips in undecoded header bytes, CRC refreshed, used to be accepted: 15 of 60)
        src = getattr(self, '_srcbuf', None)
        if src is not None and src[:6] == bytes(buf[:6]):
            try:
                import dwgmodel as _M
                a = self._header_section(src, self._pair[0].objs, m.version); b = self._header_section(bytes(buf), m.objs, m.version)
            except Exception: a = b = None
            if a and b and a[2] and b[2] and len(a[0]) == len(b[0]):
                lo, hi = b[1]; c0, c1 = b[2]
                bad = [i for i in range(len(a[0])) if a[0][i] != b[0][i] and not (lo <= i < hi) and not (c0 <= i < c1)]
                if bad: raise VerifyFailed('output header-variables section differs from the source outside HANDSEED at byte(s) %s' % bad[:6])
            elif a and b and a[2] and b[2]:
                # the seed gained or lost a byte of width (HANDSEED crossing 0xFF/0xFFFF/...): the bit-packed variables behind it shift. Compare as bit strings:
                # everything before the seed identical, everything after it identical up to the shorter data length (c4x-perf item 96)
                try:
                    (xa, ra, ca, pa), (xb, rb, cb, pb) = a, b
                    def zs(x, e):      # the stored data size (and, in the 2010+ layout, the 8 bytes after it: high dword and the bit-size field) legitimately differs
                        import struct as _st
                        ex = e - 20 - _st.unpack_from('<I', x, 16)[0]
                        return bytes(x[:16]) + b'\0\0\0\0' + (b'\0' * 8 + bytes(x[28:e]) if ex == 4 else bytes(x[20:e]))
                    A = int.from_bytes(zs(xa, ca[0]), 'big'); B = int.from_bytes(zs(xb, cb[0]), 'big'); LA, LB = ca[0] * 8, cb[0] * 8
                    bit = lambda V, L, lo, hi: (V >> (L - hi)) & ((1 << (hi - lo)) - 1)
                    pre_ok = bit(A, LA, 0, pa[0]) == bit(B, LB, 0, pb[0])
                    n = min(LA - pa[1], LB - pb[1])
                    suf_ok = bit(A, LA, pa[1], pa[1] + n) == bit(B, LB, pb[1], pb[1] + n)
                except Exception: pre_ok = suf_ok = False
                if not (pre_ok and suf_ok): raise VerifyFailed('output header-variables section changed size and its other variables differ from the source')
        # every other section (AppInfo, Preview, SummaryInfo, FileDepList, RevHistory, Template, ...) is carried over verbatim by the writer: must equal the source.
        # AcDb:Classes may only grow (class additions, R2010+). Measured on AC1018/24/27/32: a real save changes only AcDbObjects, Handles and Header.
        if src is not None and src[:6] == bytes(buf[:6]) and m.version != 'AC1015':
            import dwgload, dwgfmt
            try:
                ia = dwgfmt.r2004_open(src); ib = dwgfmt.r2004_open(bytes(buf)); names = set(ia['sections']) | set(ib['sections'])
            except Exception: names = set()
            for n in sorted(names - {'AcDb:AcDbObjects', 'AcDb:Handles', 'AcDb:Header', ''}):
                if n not in ia['sections'] or n not in ib['sections']: raise VerifyFailed('output section %s added or dropped' % n)
                x = bytes(dwgload.section(src, ia, n)); y = bytes(dwgload.section(bytes(buf), ib, n))
                if x != y and not (n == 'AcDb:Classes' and len(y) > len(x)) and not (n == 'AcDb:Preview' and _preview_same_modulo_offsets(x, y)): raise VerifyFailed('output section %s differs from the source' % n)
        # AC1015: locator 3/4 payloads (template / measurement-preview tail) and the fixed file-header area behind the locator table (bytes 97 up to the first section)
        # are carried over verbatim; measured on 3 real files (one move + one add_line): only the locator offsets/sizes and the header CRC differ (c4x-perf, item 89 open part)
        if src is not None and src[:6] == bytes(buf[:6]) and m.version == 'AC1015':
            import dwgfmt
            try: la = dwgfmt.read_r13_r2000(src)['locators']; lb = dwgfmt.read_r13_r2000(bytes(buf))['locators']
            except Exception: la = lb = None
            if la and lb and len(la) == len(lb):
                if bytes(src[97:la[0][1]]) != bytes(buf[97:lb[0][1]]): raise VerifyFailed('output AC1015 file-header area differs from the source')
                for (n, o1, z1), (n2, o2, z2) in zip(la, lb):
                    if n in (3, 4, 5) and bytes(src[o1:o1 + z1]) != bytes(buf[o2:o2 + z2]): raise VerifyFailed('output AC1015 locator %d data differs from the source' % n)
        # the OUTPUT's own checksums: object map, header/classes sections, and the CRC16 of every object that differs from the source (c4x-perf item 80)
        import dwgload, dwgfmt
        d = dwgload.load(bytes(buf))
        if not d.get('omap_ok', True): raise VerifyFailed('output object map checksum mismatch')
        bad = self._section_crc_errors(buf, d)
        if bad: raise VerifyFailed('output %s' % bad[0])
        ms = self._pair[0] if getattr(self, '_pair', None) else None
        for h, o in d['objects'].items():
            if ms is not None and h in ms.objs and ms.objs[h].raw == o.raw: continue
            r = o.raw
            if len(r) < 4 or _crc16(r[:-2], 0xC0C1) != (r[-2] | (r[-1] << 8)): raise VerifyFailed('output object %x fails its CRC16' % h)
        return 'ok %s %d objects' % (m.version, len(m.objs))


def _record_stamp_bad(j, strict=False, hdrcount=None):
    """c7x-fam2020 2026-11-13: every partition record carries a 32-bit stamp = Adler-32 of its body (137 of 137 sampled real rfa/rvt files, all records). A flipped stamp with the member re-deflated and gzip CRC + page ECC re-stamped passed every other check. Walks the joined member payload like the reader (header list, then R and Z record lists per document) with 8- then 4-byte ids; if neither width parses the whole stream structurally the check stays silent (other checks own that). Returns the first mismatching record id or None; strict=True (16-byte record headers, 2024-2026: 137 of 137 genuine streams walk with 8-byte ids) returns -1 when the walk fails, i.e. a record length or id field was damaged (flipping one record-length bit with gzip CRC and page ECC re-stamped passed every check). The 2022 layout is not strict (1 of 22 genuine 2022 streams does not walk)."""
    import zlib as _z, struct
    for W in (8, 4):
        p = 0; neg = (1 << (8 * W)) - 1; bad = None; n = len(j); okwalk = True; r0 = None
        try:
            while p + W + 4 <= n:
                first = (p == 0)
                while True:
                    if not first: p += 4
                    first = False
                    idv = int.from_bytes(j[p:p + W], 'little'); L, = struct.unpack_from('<I', j, p + W); p += W + 4 + L
                    if p > n: raise ValueError
                    if idv == neg: break
                prev = 0; nr = 0
                for _r in 'RZ':
                    while True:
                        g, = struct.unpack_from('<I', j, p); p += 4
                        idv = int.from_bytes(j[p:p + W], 'little'); st, L = struct.unpack_from('<II', j, p + W)
                        if p + W + 8 + L > n: raise ValueError
                        if bad is None and g != prev: bad = -2      # the 4-byte field before a record is the body length of the previous record (154 of 154 genuine partition streams, both id widths)
                        prev = L
                        if _r == 'R': nr += 1
                        if bad is None and _z.adler32(j[p + W + 8:p + W + 8 + L]) != st: bad = idv
                        p += W + 8 + L
                        if idv == neg: break
                if r0 is None: r0 = nr
                if p + 4 >= n or j[p:p + 4] == b'\0\0\0\0' and p + 4 + W + 4 > n: break
        except (ValueError, struct.error, IndexError):
            okwalk = False
        if okwalk:
            if bad is None and hdrcount is not None and r0 is not None and r0 > 3 and hdrcount != r0 - 1: return -3      # u32 at payload offset 14 = records of the first document minus one (146 of 146 genuine parseable streams)
            return bad
    return -1 if strict else None


def _first_member_record_sizes(streams):
    """record size (header bytes) measured on the FIRST gzip member of every Partitions/* stream, from the stored X1/X2 of the partition header: len(raw) = X2 + hs*X1.
    {16} for 2024/2026, {12} (sometimes 8) for 2017-2023. Cheap: inflates one member per partition. Empty set = nothing measurable."""
    import struct, zlib, rvtw
    out = set()
    for n, e in streams.items():
        if not n.startswith('Partitions/'): continue
        try:
            P = rvtw.Stream(e.data).payload
            if len(P) < 44: continue
            i = P.find(rvtw.GZ)
            if i < 36: continue
            do = zlib.decompressobj(-15); raw = do.decompress(P[i + 10:])
            if not do.eof: continue
            x1 = struct.unpack_from('<I', P, 24)[0]; x2 = struct.unpack_from('<I', P, 32)[0]
            if x1: out.add(round((len(raw) - x2) / x1))
        except Exception: continue
    return out


_SCHEMA_REF_CACHE = {}
def _schema_unknown_identifiers(raw, refdir, buf):
    """identifiers of a decoded Formats/Latest not present in the schema of any reference file of the SAME Revit year (BasicFileInfo); [] when there is no reference of that year"""
    import zlib, glob, cfb, rvtw
    ids = lambda r: set(re.findall(rb'[A-Za-z_][A-Za-z0-9_]{3,}', r))
    def schema(b):
        S = cfb.CFB(b).streams(); P = rvtw.Stream(S['Formats/Latest'].data).payload; i = P.find(rvtw.GZ)
        m = re.search(r'(20[12]\d)', S['BasicFileInfo'].data.decode('utf-16le', 'ignore'))
        return (m.group(1) if m else '?'), ids(zlib.decompressobj(-15).decompress(P[i + 10:]))
    key = os.path.abspath(refdir)
    if key not in _SCHEMA_REF_CACHE:
        d = {}
        for f in sorted(glob.glob(os.path.join(refdir, '*'))):
            try: y, sset = schema(open(f, 'rb').read())
            except Exception: continue
            d.setdefault(y, set()).update(sset)
        _SCHEMA_REF_CACHE[key] = d
    y, _ = schema(bytes(buf)); known = _SCHEMA_REF_CACHE[key].get(y)
    return set() if not known else {x.decode('ascii', 'replace') for x in ids(raw) - known}


def _cfb_tail(b):
    """'' when the CFB file ends at its last used sector; else a sentence naming the extra bytes. Unparseable headers return '' (other checks report those)."""
    import struct
    try:
        if b[:8] != bytes.fromhex('d0cf11e0a1b11ae1'): return ''
        ss = 1 << struct.unpack_from('<H', b, 30)[0]; hdr = ss if ss == 4096 else 512
        if (len(b) - hdr) % ss: return 'the file has %d byte(s) after its last whole sector (appended data would be lost by a rewrite)' % ((len(b) - hdr) % ss)
        if ss == 4096 and any(b[512:4096]): return 'the v4 header sector has nonzero bytes after the 512-byte header (the spec says zero; 0 of 1051 genuine local files; c4x-rvtgap: a 1-byte flip there was ACCEPTED)'
        nf = struct.unpack_from('<I', b, 44)[0]; difat = list(struct.unpack_from('<109I', b, 76))
        dsec = struct.unpack_from('<I', b, 68)[0]; nd = struct.unpack_from('<I', b, 72)[0]
        sec = lambda i: b[hdr + i * ss: hdr + (i + 1) * ss]
        for _ in range(nd):
            d = struct.unpack('<%dI' % (ss // 4), sec(dsec)); difat += list(d[:-1]); dsec = d[-1]
        fat = []
        for x in difat[:nf]: fat += struct.unpack('<%dI' % (ss // 4), sec(x))
        used = max((i for i, v in enumerate(fat) if v != 0xFFFFFFFF), default=-1) + 1
        extra = (len(b) - hdr) // ss - used
        if extra < 0: return 'the FAT marks %d sector(s) beyond the end of the file as used (a flipped FREESECT entry; c4x-rvtgap: a 1-byte flip there was ACCEPTED)' % (-extra)
        if extra > 0: return 'the file has %d unused sector(s) (%d bytes) after the last used one (appended data would be lost by a rewrite)' % (extra, extra * ss)
    except Exception: return ''
    return ''


def _et_episode(a, n, RW):
    """ElemTable tail episode (3 bytes at tail+8 in 28 B-row years, u32 at tail+8 in 40 B-row years); None if the tail is not standard"""
    t = len(a) - 6 - RW * n
    if t != (19 if RW == 28 else 24): return None
    o = 6 + RW * n + 8
    return int.from_bytes(a[o:o + (3 if RW == 28 else 4)], 'little')


def _cd_digest(buf):
    """sha1 of the decompressed Global/ContentDocuments, None if absent or unreadable"""
    import hashlib, zlib, cfb, rvtw
    try:
        st = cfb.CFB(buf).streams()['Global/ContentDocuments']; P = bytes(rvtw.Stream(st.data).payload); i = P.find(rvtw.GZ)
        return hashlib.sha1(zlib.decompressobj(-15).decompress(P[i + 10:])).hexdigest()
    except Exception: return None


def _hl_entries(buf):
    """c3x-rvtread 2026-11-22 (items 378-388): {record id: header-list body} of every header-list entry >= 100 bytes in all Partitions/N streams (8-byte ids, 2024+ layout; any parse failure leaves that stream's entries out, so the rule stays silent there). The entries are NOT covered by the Adler stamp, gzip CRC or page ECC: 8 of 8 flipped entries were accepted by every other check (Revit 2024 also opens them, damage unwitnessed)."""
    import zlib as _z, struct as _st, cfb as _c, rvtw as _w
    out = {}
    for n, st in _c.CFB(buf).streams().items():
        if not n.startswith('Partitions/'): continue
        try:
            P = _w.Stream(st.data).payload; p = P.find(_w.GZ); parts = []
            while p >= 0:
                d = _z.decompressobj(-15); parts.append(d.decompress(P[p + 10:])); p = P.find(_w.GZ, len(P) - len(d.unused_data) + 8)
            j = b''.join(parts); q = 0; first = True; n_ = len(j); tmp = {}
            while True:
                while True:
                    if not first: q += 4
                    first = False
                    idv = int.from_bytes(j[q:q + 8], 'little'); L, = _st.unpack_from('<I', j, q + 8); body = j[q + 12:q + 12 + L]; q += 12 + L
                    if L >= 100: tmp[idv] = bytes(body)
                    if idv == (1 << 64) - 1: break
                for _r in 'RZ':
                    while True:
                        q += 4; idv = int.from_bytes(j[q:q + 8], 'little'); _s, L = _st.unpack_from('<II', j, q + 8); q += 16 + L
                        if idv == (1 << 64) - 1: break
                if q + 4 >= n_: break
            out.update(tmp)
        except Exception: continue
    return out
def _hl_bad(ea, eb, declared):
    """ids whose header-list entry differs between source and output (changed, added or removed) and is not declared edited"""
    return sorted(k for k in set(ea) | set(eb) if ea.get(k) != eb.get(k) and k not in declared)
def _hl_parent_drop_ok(a, b, drops, W=8):
    """c2x-opusmoves 2026-11-27: True only when header-list entry b is EXACTLY entry a with every id of DROPS removed from a u32-counted W-byte id
    list and that list's count lowered accordingly (Revit's own delete does this to a survivor whose header parent lists named a deleted element:
    twin opus_delroom26, survivor 76001, record unchanged). Anything else (other bytes changed, an id not removed, a count not matching) is False."""
    import itertools, struct as _st
    a, b = bytes(a or b''), bytes(b or b''); drops = sorted(int(d) for d in drops or ())      # one entry per occurrence (an id named in two lists is dropped twice)
    if not drops or len(a) - len(b) != W * len(drops): return False
    occ = []
    for d in drops:
        try: n = d.to_bytes(W, 'little')
        except OverflowError: return False
        ps = [p for p in range(len(a) - W + 1) if a[p:p + W] == n]
        if not ps: return False
        occ.append(ps)
    combos = 1
    for ps in occ: combos *= len(ps)
    if combos > 256: return False
    for pick in itertools.product(*occ):
        if len(set(pick)) != len(pick) or any(abs(x - y) < W for x in pick for y in pick if x != y): continue
        cnt = {}
        for p in pick:
            q = None
            for k in range(0, (p - 4) // W + 1):
                c_at = p - 4 - k * W
                if c_at < 0: break
                c = _st.unpack_from('<I', a, c_at)[0]
                if k < c and c_at + 4 + c * W <= len(a): q = c_at; break
            if q is None: break
            cnt[q] = cnt.get(q, 0) + 1
        else:
            x = bytearray(a)
            for q, n in cnt.items(): _st.pack_into('<I', x, q, _st.unpack_from('<I', a, q)[0] - n)
            for p in sorted(pick, reverse=True): del x[p:p + W]
            if bytes(x) == b: return True
    return False
def _et_episode_bad(ta, tb):
    """c1x-rvtread 264: the ElemTable episode changes only together with a Global/ContentDocuments rewrite (0 exceptions in 63 writer/Revit outputs vs sources: 37 both equal, 26 both changed). Episode changed alone = refused."""
    ea, eb = getattr(ta, 'episode', None), getattr(tb, 'episode', None); ca, cb = getattr(ta, 'cd', None), getattr(tb, 'cd', None)
    if ea is None or eb is None or ca is None or cb is None: return []
    if ea != eb and ca == cb: return ['Global/ElemTable episode changed (%d -> %d) but Global/ContentDocuments did not' % (ea, eb)]
    return []


def _et_counter(a, n, RW, W):
    """c1x-rvtread 258: the id allocation counter in the ElemTable tail (u32 at tail+11 in 28 B-row years, u64 at tail+12 in 40 B-row years; == max id in 52 of 60 corpus samples, greater in 8, smaller in 0); None if the tail is not the standard 19/24 bytes"""
    t = len(a) - 6 - RW * n
    if t != (19 if RW == 28 else 24): return None
    o = len(a) - (8 if W == 4 else 12)
    return int.from_bytes(a[o:o + W], 'little')


def _et_counter_bad(ta, tb):
    """output counter must be >= the largest id of its own table and may not be lower than the source's (a lowered counter lets Revit hand out an id twice)"""
    out = []; ca, cb = getattr(ta, 'counter', None), getattr(tb, 'counter', None)
    if cb is None or not tb: return out
    if cb < max(tb): out.append('Global/ElemTable id counter %d is below the largest row id %d' % (cb, max(tb)))
    if ca is not None and cb < ca: out.append('Global/ElemTable id counter went down (%d -> %d)' % (ca, cb))
    return out


def _et_new_dangling(rows_a, rows_b):
    """c1x-rvtread 243: ElemTable rows (id -> raw row, 28 or 40 bytes) of source a and output b. Returns (id, ref) pairs where the per-row reference (offset 24 / 28, -1 = none) names an id missing from b's table and was not already dangling in a. Genuine Snowdon 2024-26 samples carry 13 dangling refs of their own, so only NEW ones count."""
    def dang(rows):
        out = set()
        for i, r in rows.items():
            off = 24 if len(r) == 28 else 28
            t = int.from_bytes(r[off:off + 4], 'little')
            if t != 0xffffffff and t not in rows: out.add((i, t))
        return out
    return dang(rows_b) - dang(rows_a)


class _Rows(set):
    """set of ElemTable ids that also carries the raw row bytes (id -> row)"""
    def __init__(self, rows): super().__init__(rows); self.rows = rows


_TD_CHILD = ['ElementId', 'ExternalFileReferenceType', 'LastSavedPath', 'LastSavedAbsolutePath', 'LastSavedPathType', 'LastSavedLoadState', 'DesiredPath', 'DesiredPathType', 'DesiredLoadState']
_TD_ENUM = {'ExternalFileReferenceType': {'Keynote Table', 'Assembly Code Table', 'Revit Link', 'Decal', 'CAD Link'}, 'LastSavedPathType': {'Relative to Library Locations', 'Relative to Central Model', 'Absolute'},
            'DesiredPathType': {'Relative to Library Locations', 'Relative to Central Model', 'Absolute'}, 'LastSavedLoadState': {'Loaded', 'Unloaded', 'Not Found'}, 'DesiredLoadState': {'Loaded', 'Unloaded'}}
def _rvt_meta_damage(get):
    """c6x-rvtread 2026-11-11: damage in the small metadata streams that neither page ECC nor a checksum covers (whole-stream single-bit-flip trial with this gate as judge, 2024 template, 40 flips each:
    RevitPreview4.0 40/40 missed, BasicFileInfo 40/40, TransmissionData 17/40, ProjectInformation 14/40, Contents 15/40). get(name) -> stream bytes or None. Each rule below was validated on genuine local files."""
    import struct, zlib, re
    errs = []
    pv = get('RevitPreview4.0')
    if pv:      # embedded PNG: every chunk CRC matches and IEND is reached
        i = pv.find(b'\x89PNG\r\n\x1a\n')
        if i >= 0:
            p = i + 8; why = 'PNG has no IEND'
            while p + 12 <= len(pv):
                n, t = struct.unpack_from('>I4s', pv, p)
                if p + 12 + n > len(pv): why = 'PNG chunk %s runs past the stream' % t.decode('latin1'); break
                if zlib.crc32(pv[p + 4:p + 8 + n]) != struct.unpack_from('>I', pv, p + 8 + n)[0]: why = 'PNG chunk %s CRC mismatch' % t.decode('latin1'); break
                p += 12 + n
                if t == b'IEND': why = None; break
            if why: errs.append('RevitPreview4.0: ' + why)
    pi = get('ProjectInformation')
    if pi and pi[:4] != b'PK\x03\x04': errs.append('ProjectInformation: zip signature damaged')      # all 11368 readable genuine local files start with it
    if pi and pi[:2] == b'PK':      # the zip container as a whole (central directory, names, every member CRC): the local-header-only check above misses a flip in the central directory or a later member
        import zipfile, io
        try:
            bad = zipfile.ZipFile(io.BytesIO(pi)).testzip()
            if bad is not None: errs.append('ProjectInformation: zip member %s fails its CRC' % str(bad)[:30])
        except Exception as ex_: errs.append('ProjectInformation: zip container damaged (%s)' % str(ex_)[:50])
    td = get('TransmissionData')
    if td and len(td) >= 6:      # schema of the counted XML (11368 of 11368 genuine local files conform): fixed root attributes, 9 children in order, closed enumerations
        try:
            import xml.etree.ElementTree as _ET
            n_ = struct.unpack_from('<I', td, 0)[0]
            if n_ * 2 + 4 <= len(td):
                r_ = _ET.fromstring(td[4:4 + 2 * n_].decode('utf-16le').split('?>', 1)[1].rstrip('\x00\r\n '))
                bad = None
                if r_.tag != 'TransmissionData' or r_.attrib.get('isTransmitted') not in ('false', 'true') or r_.attrib.get('userData') != '' or r_.attrib.get('version') != '5' or len(r_.attrib) != 3: bad = 'root element/attributes'
                for e_ in ([] if bad else r_):
                    if e_.tag != 'ExternalFileReference' or e_.attrib or [c_.tag for c_ in e_] != _TD_CHILD: bad = 'reference structure'; break
                    v_ = {c_.tag: c_.text or '' for c_ in e_}
                    k_ = next((k for k, ok in _TD_ENUM.items() if v_[k] not in ok), None)
                    if k_: bad = 'value of ' + k_; break
                    if not v_['ElementId'].lstrip('-').isdigit(): bad = 'ElementId not numeric'; break
                if bad: errs.append('TransmissionData: schema violated (%s)' % bad)
        except Exception: pass      # an unparsable XML is reported by the existing check
    bf = get('BasicFileInfo')
    if bf:      # BasicFileInfo text repeats facts that other (checksummed) streams hold: increment count (DocumentIncrementTable u32 at 2) and the two document GUIDs (Global/History, little-endian)
        import rvtw, uuid
        t = ''.join(bf[a_:].decode('utf-16le', 'ignore') for a_ in (0, 1))
        def inflated(name):
            d = get(name)
            if not d: return None
            try:
                P = rvtw.Stream(d).payload; i = P.find(rvtw.GZ)
                return zlib.decompressobj(-15).decompress(P[i + 10:]) if i >= 0 else None
            except Exception: return None
        # label vocabulary of the text (closed in 11368 of 11368 genuine local files): 9 labels are always there, 8 more are there unless the file is the older cloud-style variant ('Locale When Saved')
        lab_a = ('Central Model Path', 'Format', 'Open Workset Default', 'Central Model Identity', 'All Local Changes Saved To Central', "Central model's version number corresponding to the last reload latest",
                 "Central model's episode GUID corresponding to the last reload latest", 'Model Identity', 'Author')
        lab_b = ('Username', 'Build', 'Last Save Path', 'Project Spark File', 'Locale when saved', 'Unique Document GUID', 'Unique Document Increments', 'IsSingleUserCloudModel')
        old_ = 'Format:' not in t and 'Revit Build:' in t      # Revit 2017 and older text layout: no Format/Model Identity/Author labels (corpus 2017 samples)
        miss = [] if old_ else [l_ for l_ in lab_a if l_ + ':' not in t]
        if not old_ and 'Locale When Saved:' not in t: miss += [l_ for l_ in lab_b if l_ + ':' not in t]
        if miss: errs.append('BasicFileInfo: label %s missing (text damaged)' % miss[0][:30])
        if not old_ and not (bf[-2:] == b'\r\n' or bf[-4:] == b'\r\x00\n\x00' or bf[-3:-1] == b'\r\n'): errs.append('BasicFileInfo: text does not end with CR LF (cut short)')      # c1x-rvtread item 172: 1..20 byte tail cuts of BasicFileInfo were NOT flagged by source_damage (no ECC on this stream); 400 of 400 genuine local files end with CR LF
        G_ = r'([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})'      # the value redundancies below hold in 11368 / 11363 of the genuine local files
        mi_, cmi_ = re.search(r'\nModel Identity: ' + G_ + r'(?=[\r\u0a0d])', t), re.search(r'Central Model Identity: ' + G_ + r'\r', t)
        if '\nModel Identity:' in t and 'Central Model Identity:' in t and not (mi_ and cmi_ and mi_.group(1) == cmi_.group(1)): errs.append('BasicFileInfo: Model Identity and Central Model Identity differ or are malformed')
        ud_, ep_ = re.search(r'Unique Document GUID: ' + G_ + r'\r', t), re.search(r'episode GUID corresponding to the last reload latest: ' + G_ + r'\r', t)
        if 'Unique Document GUID:' in t and not (ud_ and ep_ and ud_.group(1) == ep_.group(1)): errs.append('BasicFileInfo: Unique Document GUID and the central episode GUID differ or are malformed')
        if not old_ and (not re.search(r'Format: (20\d\d)(?=Build:|\r|\n|$)', t) or not re.search(r'Open Workset Default: \d\r', t)): errs.append('BasicFileInfo: Format year or workset default malformed')
        m = re.search(r'Unique Document Increments:\s*(\d+)', t)
        if m:
            dit = inflated('Global/DocumentIncrementTable')
            if dit is not None and len(dit) >= 6 and struct.unpack_from('<I', dit, 2)[0] != int(m.group(1)) and not (m.group(1) == '1' and 60 <= struct.unpack_from('<I', dit, 2)[0] <= 70):      # families 2018-2022 carry a fixed table (62..66, 11568 of 11568 local .rfa) next to the text '1'; projects/templates and 2024 families match exactly
                errs.append('BasicFileInfo: Unique Document Increments %s does not match Global/DocumentIncrementTable' % m.group(1))
        hist = None
        for lab in ('Unique Document GUID', "Central model's episode GUID corresponding to the last reload latest"):
            g = re.search(re.escape(lab) + r':\s*([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})', t)
            if g and int(g.group(1).replace('-', ''), 16):
                if hist is None: hist = inflated('Global/History') or b''
                if len(hist) >= 106 and struct.unpack_from('<I', hist, 102)[0] > 0 and uuid.UUID(g.group(1)).bytes_le not in hist: errs.append('BasicFileInfo: %s not found in Global/History' % lab[:20])
    return errs

def _rvt_elemtable_damage(S, buf):
    """c6x-rvtread 2026-11-12: Global/ElemTable = 6-byte header (count n at +2) + n fixed-size rows + a CONSTANT tail per layout: 19 bytes (28-byte rows, projects/templates 2018-2023), 451 bytes (28-byte rows, families 2018-2022), 24 bytes (40-byte rows, 2024-2026): in every real and corpus file checked (about 11400 plus the 2017/2018 samples). A count lowered by k rows (gzip CRC and page ECC re-stamped, so no checksum notices) leaves k rows of trailing data: tail = constant + k * row size. Revit 2024 REFUSES such a file (CorruptModelException). The reader's own element list and the partition headers both follow the table count, so the stream itself is the only independent witness. Tails that are not constant + whole rows (the 4 real 2022 .rvt files with a different layout) are left alone."""
    import struct, zlib
    try:
        e = S.get('Global/ElemTable')
        if e is None: return []
        import rvtw
        P = rvtw.Stream(e.data).payload; i = P.find(rvtw.GZ)
        if i < 0: return []
        a = zlib.decompressobj(-15).decompress(P[i + 10:])
        if len(a) < 6: return []
        n = struct.unpack_from('<I', a, 2)[0]
        for rw, tails in ((28, (19, 451)), (40, (24, 184))):
            t = len(a) - 6 - rw * n
            for T in tails:
                _skip4 = False
                if t == T:      # a known layout with the right count
                    if T == 184:      # c1x-rvtread item 148: 15 of 125 genuine local 2024 families end in 160 bytes of another table + the 24-byte tail; four real rows (id repeated at +20) there would be a lowered count
                        _L = len(a) - 184
                        if all(a[_L + 40 * k:_L + 40 * k + 8] == a[_L + 40 * k + 20:_L + 40 * k + 28] for k in range(4)): return ['Global/ElemTable: 4 row(s) of trailing data after the counted rows (count %d lowered?)' % n]
                        T = 24; _skip4 = True
                    _z = {19: (0, 1, 2, 3, 10, 15, 16, 17, 18), 24: (0, 1, 2, 3, 10, 11, 16, 17, 18, 19, 20, 21, 22, 23)}.get(T)      # c3x-rvtread 2026-11-14: tail bytes that are 0 in 63 (19-byte tail) / 27 (24-byte tail) genuine files; a flipped one was accepted
                    _fl = {19: 14, 24: 15}.get(T)      # c1x-rvtread item 148: a 0/1 flag byte (T=19: 39 of 322 genuine local families carry 1; T=24: 13 of 115), anything else is damage
                    if _fl is not None and a[len(a) - T + _fl] > 1: return ['Global/ElemTable: tail byte(s) that are zero in every genuine file are non-zero (the tail was damaged)']
                    if _z and any(a[len(a) - T + j] for j in _z if not (_skip4 and j < 4)): return ['Global/ElemTable: tail byte(s) that are zero in every genuine file are non-zero (the tail was damaged)']
                    if T == 24 and a[len(a) - T + 4:len(a) - T + 8] != b'\xff\xff\xff\xff': return ['Global/ElemTable: tail sentinel is not ffffffff (the tail was damaged)']
                    if rw == 40:      # c7x-fam2020 2026-11-14: a 40-byte row whose bytes 8..11 are zero repeats its id at offset 20 (382059 rows of 55 genuine files: 0 exceptions; the rows with other shapes are not judged). One id bit flipped with gzip CRC and page ECC re-stamped passed every check.
                        _ws = sum(1 for q in range(n) if any(a[6 + 40 * q + 36:6 + 40 * q + 40])) * 20 > n      # c6x-rvtread 2026-11-18: in a WORKSHARED file +36 holds the workset number (271 distinct small values in a Revit-2024-written worksets file, 5549 of 5668 rows; the rule below flagged Revit's own output). Such files may carry u16 values there; every other file keeps the strict zero rule.
                        for q in range(n):
                            r = 6 + 40 * q
                            if any(a[r + 4:r + 8]) or any(a[r + 24:r + 28]) or any(a[r + 38:r + 40]) or (not _ws and any(a[r + 36:r + 38])): return ['Global/ElemTable: row %d has non-zero bytes in a field that is zero in every genuine row (+4, +24, +36; 288897 rows of 18 Autodesk 2024-2026 files, 0 exceptions; c5x-rvttype 2026-11-14: a duplicate-type output with 0xEE there was accepted)' % q]
                            if a[r:r + 8] != a[r + 20:r + 28] and not any(a[r + 8:r + 12]): return ['Global/ElemTable: row %d does not repeat its element id at offset 20 (the row id was damaged)' % q]
                    if rw == 28:      # c7x-fam2020 2026-11-14: a 28-byte row (2018-2023) repeats its id (u32) at offset 4: 190500 rows of 82 genuine files, 0 exceptions
                        for q in range(n):
                            r = 6 + 28 * q
                            if a[r:r + 4] != a[r + 4:r + 8]: return ['Global/ElemTable: row %d does not repeat its element id at offset 4 (the row id was damaged)' % q]
                    return []
            for T in tails:
                if t > T and (t - T) % rw == 0 and (t - T) // rw <= 8: return ['Global/ElemTable: %d row(s) of trailing data after the counted rows (count %d lowered?)' % ((t - T) // rw, n)]
                if any(t == T - k * rw for k in range(1, 9)): return ['Global/ElemTable: the count %d claims more rows than the table holds (count raised?)' % n]      # Revit 2024 refuses a count raised by one as well (CorruptModelException)
        for rw, tails in ((28, (19, 451)), (40, (24,))):      # c3x-rvtread 2026-11-14: reached only when no layout matched exactly. A count off by more than 8 rows (e.g. +1000) fell through every check above although the length fits a known layout exactly with a different count
            for T in tails:
                if len(a) - 6 - T >= 0 and (len(a) - 6 - T) % rw == 0 and (len(a) - 6 - T) // rw != n: return ['Global/ElemTable: the count %d does not match the %d rows the table holds (%d-byte rows, tail %d)' % (n, (len(a) - 6 - T) // rw, rw, T)]
    except Exception: pass      # an unparsable table is reported by the other checks
    return []



def _rvt_history_damage(S):
    """c6x-rvtread 2026-11-12: the inflated Global/History ends with a zero u32 in 11445 of 11446 real and corpus files (the exception is a 0-byte, truncated stream). A History cut short by 8 bytes with gzip CRC and page ECC re-stamped is REFUSED by Revit 2024 (InternalException) and no checksum notices."""
    import zlib
    try:
        e = S.get('Global/History')
        if e is None: return []
        import rvtw
        P = rvtw.Stream(e.data).payload; i = P.find(rvtw.GZ)
        if i < 0: return []
        a = zlib.decompressobj(-15).decompress(P[i + 10:])
        if len(a) >= 106 and a[-4:] != bytes(4): return ['Global/History: the stream does not end with its zero terminator (cut short or damaged)']
    except Exception: pass
    return []


def _rvt_partitiontable_damage(S):
    """c6x-rvtread 2026-11-12: the inflated Global/PartitionTable ends with the 8 bytes 01 00 00 00 00 00 00 00 in 11446 of 11446 real and corpus files (lengths vary: 79..16754). A table cut short by 8 bytes (gzip CRC and page ECC re-stamped) is REFUSED by Revit 2024 (CorruptModelException) and no checksum noticed."""
    import zlib
    try:
        e = S.get('Global/PartitionTable')
        if e is None: return []
        import rvtw
        P = rvtw.Stream(e.data).payload; i = P.find(rvtw.GZ)
        if i < 0: return []
        a = zlib.decompressobj(-15).decompress(P[i + 10:])
        if len(a) >= 16 and a[-8:] != bytes([1, 0, 0, 0, 0, 0, 0, 0]): return ['Global/PartitionTable: the stream does not end with its fixed terminator (cut short or damaged)']
        if 51 <= len(a) < 4096 and len(a) != 71 + 2 * __import__('struct').unpack_from('<I', a, 47)[0]: return ['Global/PartitionTable: the length %d does not match its name length field (single-entry tables are 71 + 2 * name length bytes in 11424 of 11446 real+corpus files; only 22 multi-entry tables above 16 KB differ)' % len(a)]      # closes the 8-byte cut of the 87-byte template that the end marker alone missed
    except Exception: pass
    return []


def _rvt_endmarker_damage(S):
    """c6x-rvtread 2026-11-12: the inflated Global/DocumentIncrementTable ends with a zero u32 (11446 of 11446 real+corpus files) and Global/ContentDocuments ends with ff ff ff ff 00 00 00 00 (11445 of 11446; the exception is an empty stream). A DocumentIncrementTable cut short by 8 bytes (gzip CRC and page ECC re-stamped) is REFUSED by Revit 2024 (CorruptModelException) and no checksum noticed."""
    import zlib
    out = []
    try:
        import rvtw
        for name, tail, label in (('Global/DocumentIncrementTable', bytes(4), 'a zero terminator'), ('Global/ContentDocuments', bytes([255, 255, 255, 255, 0, 0, 0, 0]), 'its fixed terminator')):
            e = S.get(name)
            if e is None: continue
            P = rvtw.Stream(e.data).payload; i = P.find(rvtw.GZ)
            if i < 0: continue
            a = zlib.decompressobj(-15).decompress(P[i + 10:])
            if len(a) >= 16 and a[-len(tail):] != tail: out.append('%s: the stream does not end with %s (cut short or damaged)' % (name, label))
    except Exception: pass
    return out

_PART_HDR_ZERO = (1, 2, 3, 4, 5, 6, 7, 10, 11, 12, 13, 17, 22, 23, 26, 27, 30, 31, 35, 37, 38, 39, 40, 41, 42, 43)



def _rvt_partition_names_damage(S):
    """c6x-rvtread 2026-11-12: every Partitions/N stream name N appears as a little-endian u32 inside the inflated Global/DocumentIncrementTable (11446 of 11446 real+corpus files). A directory name-length flip that renames a partition stream (checksum-clean, found in the directory-field flip trial) is caught when the new number does not occur in that table: about 76 percent of random wrong numbers in 300 sampled files (a small number can occur by coincidence)."""
    import zlib, struct
    try:
        parts = [int(n.split('/', 1)[1]) for n in S if n.startswith('Partitions/') and n.split('/', 1)[1].isdigit()]
        if not parts: return []
        e = S.get('Global/DocumentIncrementTable')
        if e is None: return []
        import rvtw
        P = rvtw.Stream(e.data).payload; i = P.find(rvtw.GZ)
        if i < 0: return []
        a = zlib.decompressobj(-15).decompress(P[i + 10:])
        if len(a) < 6: return []
        miss = [p for p in parts if struct.pack('<I', p) not in a]
        if max(parts) > 0 and struct.unpack_from('<H', a, 2)[0] != max(parts) + 1: return ['Partitions/%d: Global/DocumentIncrementTable count %d is not partition number + 1 (stream renamed or table damaged)' % (max(parts), struct.unpack_from('<H', a, 2)[0])]      # c7x-rvtread queue 92f: renaming 61 -> 60 passed the occurrence test (small integers occur by chance); the table's u16 at 2 equals max partition number + 1 in 251 of 251 corpus+real files with a non-zero partition number
        if miss: return ['Partitions/%d: this partition number does not occur in Global/DocumentIncrementTable (stream renamed or table damaged)' % miss[0]]
    except Exception: pass
    return []


def _rvt_cd_partition_link(S):
    """c6x-rvtread 2026-11-12: the first u16 of the inflated Global/ContentDocuments equals the u16 at offset 8 of EVERY partition payload header (11445 of 11446 real+corpus files; the exception is the truncated file with an empty ContentDocuments). Revit 2024 REFUSES a file whose partition header offset 8 was flipped (page ECC re-stamped; CorruptModelException) and no checksum noticed: offset 8 is variable (10 values), so the constants rule cannot cover it, this cross-stream equality can."""
    import zlib, struct
    try:
        cdn = S.get('Global/ContentDocuments')
        if cdn is None: return []
        import rvtw
        P = rvtw.Stream(cdn.data[:rvtw.PAGE_STORED * 2]).payload; i = P.find(rvtw.GZ)
        if i < 0: return []
        cd = zlib.decompressobj(-15).decompress(P[i + 10:i + 10 + 4000])
        if len(cd) < 6: return []
        u = struct.unpack_from('<H', cd, 0)[0]
        if len(cd) >= 32 and struct.unpack_from('<H', cd, 6)[0] != (u - 1) & 0xFFFF: return ['Global/ContentDocuments: the word at offset 6 is not the first word minus one (damaged start of the stream; 4054 of 4054 non-trivial streams conform)']
        for n, e in S.items():
            if not n.startswith('Partitions/'): continue
            ph = rvtw.Stream(e.data[:rvtw.PAGE_STORED * 2]).payload
            if len(ph) >= 44 and struct.unpack_from('<H', ph, 8)[0] != u:
                return ['%s: header word at offset 8 differs from the first word of Global/ContentDocuments' % n]
    except Exception: pass
    return []

def _ecc_last_shape_ok(N):
    """c5x-opusupgrade 2026-11-30: the last ECC page of a paged stream has a size Revit writes (rvtw.last_shape_ok): ecc.params(N)=(d,u,L)
    with odd u>65 and L==2^d-1, or u==65 and N one of Revit's least-parity choices (where a cheaper d exists for the same data, e.g.
    N=5030 (11,65,619) vs Revit's 5047 (9,79,511), Revit never writes it). Revit-written: 988 of 988 last pages accepted (Partitions/
    Global/Formats, 224 corpus + sample files 2017-2026). Revit 2022/2023 VM, single variable: every other size tried is CorruptModel
    (shrink, grow and same-shape N=5030 alike); 17 of 17 PASS sizes accepted."""
    import ecc, rvtw
    f = getattr(rvtw, 'last_shape_ok', None)
    if f is not None: return f(N)
    # c4x-rvtgap 2026-12-06: NO weaker fallback. The old coarse rule (u == 65 accepted) ACCEPTS sizes Revit refuses as CorruptModel (N=5030, N=4160), so a write-lab library without last_shape_ok must make the gate refuse, not guess.
    raise RuntimeError('write-lab rvtw has no last_shape_ok (library too old): refusing to judge the last ECC page shape')

def _rvt_contents_damage(h):
    """damage in the Contents stream header/blocks; h = stream bytes. Same rules as before the 2026-11-11 extraction plus the two constant blocks (11338 of 11338 genuine local files)."""
    import struct, zlib
    errs = []
    if len(h) >= 16:
        if h[5:8] != b'\0\0\0' or h[8:12] != b'\1\0\0\0' or h[13:16] != b'\0\0\0': errs.append('Contents: fixed header field damaged (Revit refuses such a file)')
        L1 = h[4]; n12 = int.from_bytes(h[12:16], 'little')      # byte 12 (a count, 0..3): the second block's magic sits at 82 + count (Revit <= 2024) or at 16 (2025/2026, count 0); true in 78 of 78 corpus files; Revit refuses a flipped count (VM, 2024)
        if L1 in (26, 27, 28):
            j = 16 if L1 == 28 else 82 + n12
            if h[j:j + 4] != b'b\x19"\x05': errs.append('Contents: block layout damaged (count field does not match the second block position)')
            _T = bytes.fromhex('0200000008000000' + '0100010001000100020002000400040004000400040004000800080008000800')      # c6x-rvtread queue 109: after the n-byte prefix at 16 every 2017-2024 file (60 of 60) carries this 40-byte table; a flipped bit at byte 24 makes offline Revit 2024 refuse the file
            if L1 != 28 and h[16 + n12:16 + n12 + 40] != _T: errs.append('Contents: fixed table damaged (Revit refuses such a file)')
            if L1 != 28 and h[16 + n12 + 48:j] != bytes.fromhex('020000000900d82100000010000000000000'): errs.append('Contents: fixed block after the table damaged')      # constant in 11338 of 11338 genuine local files (c6x-rvtread 2026-11-11, flip trial: 15 of 40 Contents flips were missed)
            if h[j + 8:j + 18] != bytes.fromhex('1f8b080000000000000b'): errs.append('Contents: gzip header of the second block damaged')      # constant in 11338 of 11338 files with the 26/27 layout and 30 of 30 with the 2025/2026 layout
            if L1 == 28 and h[:16] != bytes.fromhex('62192205' '1c000000' '01000000' '00000000'): errs.append('Contents: fixed 2025/2026 header damaged')      # c6x-rvtread queue 110: constant in 18 of 18 corpus files 2025/2026
            if h[j:j + 4] == b'b\x19"\x05':      # the second block is a gzip stream; its crc/size trailer is valid in 78 of 78 corpus files (a flip inside it, e.g. offset 140 of the 2024 template, opened in Revit 2024 but is still changed data)
                try:
                    _o = zlib.decompressobj(-15); _r = _o.decompress(h[j + 18:]); _t = _o.unused_data[:8]
                    if len(_t) != 8 or struct.unpack('<II', _t) != (zlib.crc32(_r) & 0xffffffff, len(_r) & 0xffffffff): errs.append('Contents: gzip block crc/size mismatch')
                    if len(_o.unused_data) - 8 > (57 if len(h) < 1000 else 160): errs.append('Contents: %d bytes after the gzip block (genuine files carry up to 57; Revit 2020 refuses a stream declared longer than its data)' % (len(_o.unused_data) - 8))      # c1x-rvtread 197: Revit-built worksharing scenes (Contents 6.3 KB, 2 of 2) carry 92/97 tail bytes and open in Revit, so a Contents over 1000 bytes may carry up to 160; c7x-fam2020 11-14: 2982 of 2985 genuine local files have 42..57, the three Revit-refused size+16 files (2018/2019/2020) have 64/66
                except Exception as ex: errs.append('Contents: gzip block does not inflate (%s)' % str(ex)[:60])
    return errs

def _rec_keys(ds):
    """{(chain, doc index, id, occurrence): body} over the H, R and Z chains of parsed partition documents"""
    out = {}
    for n, d in enumerate(ds):
        for ch in 'HRZ':
            seen = {}
            for r in d[ch]:
                o = seen.get(r[0], 0); seen[r[0]] = o + 1; out[(ch, n, r[0], o)] = r[1]
    return out

def _bigdifat(h):
    """files over ~450 MB have more than 109 FAT sectors: the header DIFAT start/count then point at DIFAT sectors (3 genuine local files of 0.95-1.0 GB: nfat 228-241, 1 DIFAT sector); the 'DIFAT start = ENDOFCHAIN, count 0' constant only holds below that (c1x-rvtread item 190)"""
    import struct
    nf, ds, nd = struct.unpack_from('<I', h, 44)[0], struct.unpack_from('<I', h, 68)[0], struct.unpack_from('<I', h, 72)[0]
    return nf > 109 and nd == -(-(nf - 109) // 1023) and ds < 0xFFFFFFFA

class RvtAdapter:
    name = 'rvt'
    def __init__(self, lib=None, elements_fn=None):
        lib = lib or os.environ.get('SAVEGATE_RVT_LIB') or os.path.expanduser('~/rvt-research/write-lab')
        if lib not in sys.path: sys.path.insert(0, lib)
        self.elements_fn = elements_fn      # optional: buf -> {key: comparable} (reader element/parameter dump)

    def sniff(self, buf):
        if buf[:8] != bytes.fromhex('d0cf11e0a1b11ae1'): return None
        import cfb
        try: c = cfb.CFB(buf); s = c.streams()
        except Exception: return None
        if 'BasicFileInfo' not in s or 'Global/ElemTable' not in s and 'Global/Latest' not in s: return None
        t = s['BasicFileInfo'].data.decode('utf-16le', 'ignore')
        m = re.search(r'(20[12]\d)', t)
        v = m.group(1) if m else '?'
        bm = re.search(r'(20[12]\d)[01]\d[0-3]\d_\d{4}', t)      # build stamp YYYYMMDD_HHMM: a Revit year Y writes builds of Y-2..Y; a bigger gap = the year field was damaged/relabelled, the layout may not be the one the writer expects
        if m and bm and v in RVT_WRITABLE and not (-1 if int(v) <= 2024 else 0) <= int(v) - int(bm.group(1)) <= 2:      # c5x-opusyears: a year-Y update can ship in Y+1 (real Revit 2020 file, build 20210420); allowed up to 2024 where the Contents byte / record size below still separate Y from Y+1, strict for 2025/2026 (identical layouts)
            raise UnsupportedVersion('Revit file says %s but its build stamp is %s: the year field looks damaged or edited, so the page layout cannot be trusted. The file was not touched; open it in Revit and Save As to repair it.' % (v, bm.group(1)))
        if v in RVT_WRITABLE and 'Contents' in s and len(s['Contents'].data) > 4:
            # c1x-rvtread 2026-11-08: Contents byte 4 is 27 in every 2024 file (168 of 168) and 28 in every 2025/2026 file (168 of 168); a year field edited between those layouts (build-stamp gap 2 hides 2024 -> 2025) must not select the wrong writer layout
            l1 = s['Contents'].data[4]
            if l1 != RVT_CONTENTS_LAYOUT.get(v, 28):
                raise UnsupportedVersion('Revit file says %s but its Contents header layout (%d) belongs to another year: the year field looks edited or damaged. The file was not touched; open it in Revit and Save As.' % (v, l1))
        if v in RVT_WRITABLE:
            hs = _first_member_record_sizes(s)
            if hs and hs != RVT_RECORD_SIZES.get(v, {16}):       # 2024/2026 partitions hold 16-byte records; 2017-2023 files hold 12 (4-byte ids): a pre-2024 file with a relabelled year would be rewritten with the wrong layout
                raise UnsupportedVersion('Revit file says %s but its partitions use a %s-byte record layout (a pre-2024 file): the year field looks edited or damaged, so the writer would use the wrong layout. The file was not touched; open it in Revit and Save As.' % (v, '/'.join(str(x) for x in sorted(hs))))
        if v not in RVT_WRITABLE:
            raise UnsupportedVersion('Revit %s file cannot be saved: writable years are %s. The file was not touched; open it in Revit and Save As a '
                                     'writable year, or save the edit as a new file with the writer.' % (v, ', '.join(RVT_WRITABLE)))
        return v

    def source_damage(self, buf, ref=None):
        """problems in the SOURCE bytes the reader tolerates but the writer would carry over unchanged: bad page ECC, gzip CRC/size mismatch, bad inflate, unreadable container.
        Plain XML / raw gzip streams carry no page ECC. [] = nothing found. (c3x-rvtgap: a zeroed 64-byte run used to be saved back without any warning.)"""
        import struct, zlib, cfb, rvtw, ecc, wlpart
        errs = []
        try:
            _c = cfb.CFB(bytes(buf)); S = _c.streams()
            _ns = sum(1 for e_ in _c.entries if e_.type == 2)
        except Exception as ex: return ['container unreadable: %s' % ex]
        if _ns != len(S): return ['directory: %d stream entries but %d distinct reachable stream names (duplicate name or entry outside the tree); a save would drop or merge streams' % (_ns, len(S))]      # 0 of 11446 genuine local files
        _hd = bytes(buf[:512]) if len(buf) >= 512 else b''
        if len(_hd) == 512 and _hd[:8] == bytes.fromhex('d0cf11e0a1b11ae1'):      # c6x-rvtread 2026-11-11: header fields that are CONSTANT in 11446 of 11446 genuine local files (a flip there passed the gate silently: 49 of 76 header bytes x 2 flips each were not flagged)
            _hv = (_hd[8:24] == bytes(16), struct.unpack_from('<H', _hd, 24)[0] == 62, struct.unpack_from('<H', _hd, 26)[0] == 4, struct.unpack_from('<H', _hd, 28)[0] == 0xFFFE,
                   _hd[34:40] == bytes(6), struct.unpack_from('<I', _hd, 52)[0] == 0, struct.unpack_from('<I', _hd, 56)[0] == 4096, (struct.unpack_from('<I', _hd, 68)[0] == 0xFFFFFFFE and struct.unpack_from('<I', _hd, 72)[0] == 0) or _bigdifat(_hd))
            if not all(_hv): errs.append('container header: a constant field (class id / version / byte order / reserved / transaction signature / mini-stream cutoff / DIFAT) differs from every genuine Revit file')
            try:      # counts that equal what the FAT/DIFAT say in 11446 of 11446 genuine local files: FAT sector count = used DIFAT entries, directory sector count = directory chain length, mini-FAT sector count = mini-FAT chain length
                _nf, _nd, _ds, _ms, _nm = (struct.unpack_from('<I', _hd, o_)[0] for o_ in (44, 40, 48, 60, 64)); _dif = struct.unpack_from('<109I', _hd, 76)
                _ssz = 1 << struct.unpack_from('<H', _hd, 30)[0]
                if _nf > 109: pass      # DIFAT-chained file: the header lists only the first 109 FAT sectors, FAT-derived checks below are skipped (item 190)
                elif _nf != sum(1 for x_ in _dif if x_ != 0xFFFFFFFF): errs.append('container header: FAT / directory / mini-FAT sector counts disagree with the FAT and DIFAT')
                elif _ssz == 4096 and all(_hv):
                    _fat = []
                    for x_ in _dif[:_nf]: _fat += struct.unpack_from('<%dI' % (_ssz // 4), bytes(buf), (x_ + 1) * _ssz)
                    def _ln(s_):
                        n_ = 0
                        while s_ < 0xFFFFFFFA and n_ <= len(_fat): n_ += 1; s_ = _fat[s_]
                        return n_
                    if _nf != sum(1 for x_ in _dif if x_ != 0xFFFFFFFF) or _nd != _ln(_ds) or _nm != (_ln(_ms) if _ms < 0xFFFFFFFA else 0):
                        errs.append('container header: FAT / directory / mini-FAT sector counts disagree with the FAT and DIFAT')
            except Exception: pass      # an unparsable FAT is reported by the other checks
        try:      # c3x-rvtread 2026-11-11: directory-entry fields no reader checks but a flip changes the file: in 1500 of 1500 sampled genuine local files (19524 streams) every in-use entry has colour 0/1, name length = name + terminator, zero name padding, sibling/child ids inside the directory, and every STREAM entry has child = NOSTREAM, zero CLSID / state bits / timestamps and a zero size high dword (flips there were not flagged: 26 of 34 child, 34 of 34 CLSID/state/times, 34 of 34 colour)
            if len(_hd) == 512 and all(_hv) and struct.unpack_from('<I', _hd, 44)[0] <= 109:
                _b = bytes(buf); _ssz = 1 << struct.unpack_from('<H', _hd, 30)[0]; _dif = struct.unpack_from('<109I', _hd, 76); _nf = struct.unpack_from('<I', _hd, 44)[0]
                _fat = []
                for x_ in _dif[:_nf]: _fat += struct.unpack_from('<%dI' % (_ssz // 4), _b, (x_ + 1) * _ssz)
                _s = struct.unpack_from('<I', _hd, 48)[0]; _de = []; _g = 0
                while _s < 0xFFFFFFFA and _g <= len(_fat):
                    for k_ in range(_ssz // 128): _de.append(_b[(_s + 1) * _ssz + k_ * 128:(_s + 1) * _ssz + k_ * 128 + 128])
                    _s = _fat[_s]; _g += 1
                _bad = 0
                for _i_, e_ in enumerate(_de):
                    if e_[66] not in (0, 1, 2, 5) or (_i_ == 0 and e_[66] != 5) or (_i_ and e_[66] == 5): _bad += 1; continue      # c7x-rvtread 2026-11-13: Root Entry type flipped 5 -> 0x15 was accepted by every rule here and REFUSED by Revit 2024 (COleException 'docfile has been corrupted', VM-judged, r85 e0type)
                    if e_[66] == 0: continue
                    nl_ = struct.unpack_from('<H', e_, 64)[0]; l_, r_, c_ = struct.unpack_from('<3I', e_, 68)
                    if e_[67] not in (0, 1) or nl_ % 2 or not 2 <= nl_ <= 64 or e_[nl_ - 2:nl_] != b'\0\0' or any(e_[nl_:64]) or any(e_[:nl_ - 2][i_:i_ + 2] == b'\0\0' for i_ in range(0, nl_ - 2, 2)): _bad += 1
                    elif any(v_ != 0xFFFFFFFF and v_ >= len(_de) for v_ in (l_, r_, c_)): _bad += 1
                    elif e_[66] == 5 and any(e_[96:100]): _bad += 1      # root entry state bits: 0 in 796 of 796 corpus and real local files (queue 92d: 2025/2023 sweeps accepted a flip)
                    elif e_[66] == 1 and (any(e_[96:100]) or struct.unpack_from('<I', e_, 116)[0] or any(e_[120:128])): _bad += 1      # c7x-rvtread queue 92: storage entry with state bits, start sector or size set (2026/2022 sweep: accepted by every other rule)
                    elif e_[66] == 2 and (c_ != 0xFFFFFFFF or any(e_[80:116]) or struct.unpack_from('<I', e_, 124)[0]): _bad += 1
                if _bad: errs.append('directory: %d entr%s with a damaged name length / colour / padding / sibling id, or a stream entry with child, CLSID, state, times or size high bits set' % (_bad, 'y' if _bad == 1 else 'ies'))
                _cb = 0; _own = set()      # c1x-rvtread item 183/184: every regular (size >= 4096) stream chain must hold ceil(size/sector) sectors and end with ENDOFCHAIN; a last FAT entry flipped to free/FAT-sector was accepted by validate and source_damage (0 of 300 genuine local files differ)
                for e_ in _de:
                    if len(e_) == 128 and e_[66] == 2:
                        _sz = struct.unpack_from('<I', e_, 120)[0]; _s2 = struct.unpack_from('<I', e_, 116)[0]
                        if _sz < 4096: continue
                        _n2 = 0
                        while _s2 < 0xFFFFFFFA and _n2 <= len(_fat):
                            if (0, _s2) in _own: _cb += 1; break      # cross-linked chains (c1x-rvtread item 187)
                            _own.add((0, _s2)); _n2 += 1; _s2 = _fat[_s2] if _s2 < len(_fat) else 0xFFFFFFFB
                        if _s2 != 0xFFFFFFFE or _n2 != -(-_sz // _ssz): _cb += 1
                _mf = []; _s3 = struct.unpack_from('<I', _hd, 60)[0]; _g3 = 0      # mini-stream chains (size < 4096, 64-byte sectors) need the same ENDOFCHAIN rule (14/14 last-entry flips accepted before)
                while _s3 < 0xFFFFFFFA and _g3 <= len(_fat): _mf += struct.unpack_from('<%dI' % (_ssz // 4), _b, (_s3 + 1) * _ssz); _s3 = _fat[_s3]; _g3 += 1
                for e_ in _de:
                    if len(e_) == 128 and e_[66] == 2:
                        _sz = struct.unpack_from('<I', e_, 120)[0]; _s2 = struct.unpack_from('<I', e_, 116)[0]
                        if _sz == 0 or _sz >= 4096: continue
                        _n2 = 0
                        while _s2 < 0xFFFFFFFA and _n2 <= len(_mf):
                            if (1, _s2) in _own: _cb += 1; break
                            _own.add((1, _s2)); _n2 += 1; _s2 = _mf[_s2] if _s2 < len(_mf) else 0xFFFFFFFB
                        if _s2 != 0xFFFFFFFE or _n2 != -(-_sz // 64): _cb += 1
                if _cb: errs.append('container: %d stream FAT chain(s) do not end with ENDOFCHAIN after ceil(size/sector) sectors (last FAT entry damaged)' % _cb)
        except Exception: pass
        t = _cfb_tail(bytes(buf))     # c2x-crossplat: bytes after the last used sector are DROPPED by the rewrite (the DWG gate already refuses a tail); 5289 of 5289 genuine local Revit files have none
        if t: errs.append(t)
        # c6x-rvtread: a damaged directory/FAT entry can shorten a stream or make it vanish without any parse error (Precast 2024: 14 of 40 directory-sector bit flips changed the data silently; the writer would carry the damage over)
        for need in ('BasicFileInfo', 'Formats/Latest', 'Global/Latest', 'Global/ElemTable', 'Global/PartitionTable', 'Global/History', 'Global/DocumentIncrementTable', 'Global/ContentDocuments', 'Contents', 'TransmissionData'):      # the last three exist in 11446 of 11446 genuine local files (RevitPreview4.0: 11222, ProjectInformation: 398 only, so those stay optional)
            if need not in S: errs.append('required stream %s is missing (directory entry damaged?)' % need)
            elif len(S[need].data) < 64: errs.append('core stream %s holds only %d bytes (emptied or cut; smallest genuine core stream is 82 bytes in 276 local files)' % (need, len(S[need].data)))      # c1x-rvtread item 145
        try:      # c1x-rvtread item 161 (candidate, pending Revit verdict): footer after the last gzip member of Contents is >= 42 bytes in 451 of 451 genuine local rvt/rte; a cut-short footer was accepted
            _c = S['Contents'].data
            if len(_c) < 4096:
                import zlib as _z2
                _i = _c.rfind(b'\x1f\x8b\x08')
                if _i >= 0:
                    _d = _z2.decompressobj(-15); _d.decompress(_c[_i + 10:])
                    if _d.eof and len(_d.unused_data) - 8 < 42: errs.append('Contents footer after the last gzip member is %d bytes (cut short; genuine files have at least 42)' % (len(_d.unused_data) - 8))
        except Exception: pass
        if not any(n.startswith('Partitions/') for n in S): errs.append('no Partitions/* stream')
        _pn = [n for n in S if n.startswith('Partitions/') and not n[11:].isdigit()]
        if _pn: errs.append('Partitions member name is not a decimal number (damaged directory entry name)')      # c7x-rvtread queue 92d: name byte flip of a partition entry ('61' -> '&1') was accepted; all digits in 248 of 248 corpus+real files
        try:      # c7x-rvtread queue 117: Formats/Latest size -16 (2022 Precast, directory size low byte flip) shortens the last ECC page, the payload loses 22 bytes and the last gzip member is incomplete; Revit 2022 hangs/crashes (reproduced twice, clean control opens). Every gzip member found in Formats/Latest and Global/Latest must inflate to its end: 0 of 226 genuine corpus+real files flagged.
            import zlib as _z
            for _n in ('Formats/Latest', 'Global/Latest'):
                if _n not in S: continue
                _P = rvtw.Stream(S[_n].data).payload; _p = _P.find(b'\x1f\x8b\x08')
                while _p >= 0:
                    _o = _z.decompressobj(31)
                    try: _o.decompress(_P[_p:])
                    except _z.error: _o = None
                    if _o is None or not _o.eof: errs.append('%s: a gzip member is incomplete or damaged (stream truncated, directory size damaged?)' % _n); break
                    _p = _P.find(b'\x1f\x8b\x08', len(_P) - len(_o.unused_data))
        except Exception: pass
        try:      # the declared size must need exactly the sectors of its chain (a 'bytes after size are zero padding' test was tried and removed: real Revit .rvt leave non-zero bytes after the size in RevitPreview4.0, Contents, ElemTable, 20 of the .rvt/.rte/.rfa corpus files)
            cc = cfb.CFB(bytes(buf))
            _seen = {}      # c7x-rvtread queue 91b: a mini-FAT/FAT entry redirected into ANOTHER stream's chain (2026 template, mini-FAT entry 100: 101 -> 117) passed every size check and Revit 2026 refuses it (CorruptModelException): no sector may belong to two chains
            for e in cc.entries:
                if e.type != 2: continue
                small = e.size < cc.cutoff; fat = cc.minifat if small else cc.fat; unit = cc.mss if small else cc.ss
                s, k = e.start, 0
                while s < 0xFFFFFFFA and k <= len(fat) and s < len(fat):
                    if (small, s) in _seen:
                        errs.append('%s: sector %d is also used by %s (cross-linked chains; Revit refuses such a file)' % (e.name, s, _seen[(small, s)])); break
                    _seen[(small, s)] = e.name; s = fat[s]; k += 1
                if k != -(-e.size // unit): errs.append('%s: directory size %d needs %d sector(s) but its chain has %d (size field damaged)' % (e.name, e.size, -(-e.size // unit), k))
        except Exception as ex: errs.append('directory chain check failed: %s' % ex)
        for n, e in S.items():
            if len(e.data) != e.size: errs.append('%s holds %d bytes but its directory entry declares %d (FAT chain or directory damaged)' % (n, len(e.data), e.size))
        # c7x-rvtread queue 69b (relaxed 2026-11-08 after 10 of 32 REAL 2005-2024 files were falsely flagged): BasicFileInfo = small header (record 1 starts at byte 6, 10 or 14 depending on the file), then length-prefixed UTF-16 records; one start offset must fit 3 records. 0 of 32 real + 78 corpus files flagged; flips of the prefix bytes in the 2024 layout are detected.
        b = S.get('BasicFileInfo')
        if b is not None:
            d_ = b.data; _ok = False
            for st_ in (6, 10, 14):
                p_ = st_; k_ = 0; good_ = len(d_) >= st_ + 4
                while good_ and p_ + 4 <= len(d_) and k_ < 3:
                    n_ = struct.unpack_from('<I', d_, p_)[0]; good_ = not (p_ + 4 + 2 * n_ > len(d_) or n_ > 4096 or n_ == 0 and k_ == 0); p_ += 4 + 2 * n_; k_ += 1
                if good_ and k_ == 3: _ok = True; break
            if not _ok: errs.append('BasicFileInfo: length-prefixed record structure damaged')
        # c7x-rvtread queue 69d: ProjectInformation = one zip local entry (deflate): crc32 and size in its header must match the inflated data (0 of 109 corpus files flagged; 85 of 131 sampled single-byte flips detected, the rest hit name/time/version fields)
        pi_ = S.get('ProjectInformation')
        if pi_ is not None and pi_.data[:4] == b'PK\x03\x04' and len(pi_.data) >= 30:
            d_ = pi_.data; fl_, me_ = struct.unpack_from('<HH', d_, 6); crc_, cs_, us_, nl_, xl_ = struct.unpack_from('<IIIHH', d_, 14)
            if me_ == 8 and not fl_ & 8:
                try:
                    _o = zlib.decompressobj(-15); _r = _o.decompress(d_[30 + nl_ + xl_:])
                    if len(_r) != us_ or zlib.crc32(_r) & 0xffffffff != crc_: errs.append('ProjectInformation: zip crc/size mismatch')
                except Exception as ex: errs.append('ProjectInformation: zip entry does not inflate (%s)' % str(ex)[:60])
        # c7x-rvtread queue 71 (relaxed 2026-11-08: 3 of 32 real files carry extra bytes after the counted XML): TransmissionData = u32 char count + UTF-16 XML; count must fit the stream and the counted XML must parse (0 of 32 real + 78 corpus files flagged; 342 of 532 sampled one-byte flips detected)
        td_ = S.get('TransmissionData')
        if td_ is not None:
            d_ = td_.data
            try:
                import xml.etree.ElementTree as _ET
                n_ = struct.unpack_from('<I', d_, 0)[0] if len(d_) >= 6 else 1 << 30
                if n_ * 2 + 4 > len(d_): errs.append('TransmissionData: length prefix does not fit the stream')
                else: _ET.fromstring(d_[4:4 + 2 * n_].decode('utf-16le').split('?>', 1)[1].rstrip('\x00\r\n '))
            except Exception as ex: errs.append('TransmissionData: XML does not parse (%s)' % str(ex)[:60])
        # c5x-fam2020 2026-11-14: BasicFileInfo carries the Revit year twice, as the leading u32-length-prefixed UTF-16 string and in the 'Format: YYYY' line; Revit reads this stream first (version check). A changed 'Format:' year (2026 -> 2025/2027/2016) was ACCEPTED by every other check. Both present and different = damaged (1597 of 1597 local files agree, 78 older-layout files have no match and are skipped; the 6 disagreeing files are deliberate year-relabel tests)
        bf_ = S.get('BasicFileInfo')
        if bf_ is not None:
            import re as _rey
            _bd = bytes(bf_.data); _y1 = _rey.match(rb'.{0,24}?\x04\x00\x00\x00((?:\d\x00){4})', _bd, _rey.S); _y2 = _rey.search(rb'o\x00r\x00m\x00a\x00t\x00:\x00 \x00((?:\d\x00){4})', _bd)
            if _y1 and _y2 and _y1.group(1) != _y2.group(1): errs.append('BasicFileInfo: leading year %s differs from the Format: year %s' % (_y1.group(1)[::2].decode(), _y2.group(1)[::2].decode()))
        # c5x-fam2020 2026-11-14: PartAtom = plain (unframed) UTF-8 XML, no checksum; a single flipped character ('</Default_Elevation>' -> '</Default_Elevati/n>') passed every other check (6 of 6 accepted flips in PartAtom text). Revit 2025/2026 opened such a file clean, so this is hygiene, not a proven Revit failure. 785 of 785 genuine local files parse, 0 false positives
        pa_ = S.get('PartAtom')
        if pa_ is not None and pa_.data[:5] == b'<?xml':
            try:
                import xml.etree.ElementTree as _ETp
                _ETp.fromstring(bytes(pa_.data).rstrip(b'\x00\r\n '))
            except Exception as ex: errs.append('PartAtom: XML does not parse (%s)' % str(ex)[:60])
        # c5x-fam2020 2026-11-14: RevitPreview4.0 = serialized field schema (u32 length + name 'm_...' records) in front of the PNG; PNG CRC rules do not cover it and a flipped length byte (0x0d -> 0x4d before 'm_widthInFeet') was accepted. Every 'm_' name must be preceded by its u32 length (572 of 572 genuine local files, 52 distinct header forms, 0 flagged)
        rp_ = S.get('RevitPreview4.0')
        if rp_ is not None:
            _d = bytes(rp_.data); _i = _d.find(b'\x89PNG')
            if _i > 0:
                import re as _re
                for _m in _re.finditer(rb'm_[A-Za-z0-9]+', _d[:_i]):
                    if _m.start() < 4 or struct.unpack_from('<I', _d, _m.start() - 4)[0] != len(_m.group()):
                        errs.append('RevitPreview4.0: header field-name length prefix does not match %r at %d' % (_m.group()[:24], _m.start())); break
        # c6x-rvtread queue 105: fixed header fields of Contents (bytes 5-7 = 0, 8-11 = 1, 13-15 = 0 in all 78 corpus files 2017-2026). A single flipped bit in 5, 6, 9, 10 or 11 makes offline Revit 2024 refuse the file ('needs to be recovered' / 'saved by a later version'); no checksum covers them. Byte 0 (magic) flips open fine and are not tested.
        c = S.get('Contents')
        if c is not None: errs += _rvt_contents_damage(c.data)
        try: _refS = cfb.CFB(bytes(ref)).streams() if ref is not None else None
        except Exception: _refS = None
        _h18 = {}
        for n, e in S.items():
            if n in rvtw.PLAIN or n.startswith('\x05'): continue      # OLE property-set streams are plain
            d = e.data
            if _refS is not None and n in _refS and _refS[n].data == d: continue      # ref = bytes of a file that already passed this gate (the source of an edit): a stream identical to it needs no second check
            if n == 'Formats/Latest':      # c7x-fam2020: raw gzip with no usable checksum; a 512-byte overwrite inside it passed unnoticed (10/30 local rfa). The strict schema parse rejects every damaged copy tried (48/48) and accepts clean ones (12/12)
                try:
                    import fmt_parser
                    P = rvtw.Stream(d).payload; i = P.find(rvtw.GZ)
                    do = zlib.decompressobj(-15); raw = do.decompress(P[i + 10:]); tr = do.unused_data[:8]
                    if len(tr) == 8 and (struct.unpack('<II', tr) != (zlib.crc32(raw) & 0xffffffff, len(raw) & 0xffffffff)): errs.append('%s: gzip crc/size mismatch' % n)      # the trailer is valid in 78 of 78 corpus files (the old comment 'no usable checksum' was wrong): closes the silent 1-bit flips seen in 3 of 3 bit-flip trials
                except ImportError: raw = None
                except Exception as ex: errs.append('%s: %s %s' % (n, type(ex).__name__, ex)); continue
                if raw is not None:
                    ref = os.environ.get('SAVEGATE_RVT_SCHEMA_REF')      # opt-in: directory of clean same-year Revit files; an identifier in the schema that none of them contains = damaged name (a 1-bit flip made 'm_orderedViewSheetList' read 'm_ParamedViewSheetList' and the structural parse accepted it). Leave-one-out on 18 corpus files: 0 false positives
                    if ref and os.path.isdir(ref):
                        unk = _schema_unknown_identifiers(raw, ref, buf)
                        if unk: errs.append('%s: schema identifier(s) not found in any reference file: %s' % (n, ', '.join(sorted(unk)[:5])))
                    try: fmt_parser.parse(raw)
                    except Exception as ex: errs.append('%s: schema does not parse (%s)' % (n, str(ex)[:120]))
            if (d[:5] == b'<?xml' or d[:2] == b'\x1f\x8b') and n not in ('Formats/Latest', 'Global/Latest'): continue      # c7x-rvtread queue 118: Formats/Latest and Global/Latest ARE ECC-paged although they start with the gzip magic; their page ECC held in 226 of 226 genuine files, and a directory size flip that resizes the last page (2022/2024 Formats/Latest +-16) made the last page fail ECC unnoticed
            full = len(d) // rvtw.PAGE_STORED
            pg = [d[i * rvtw.PAGE_STORED:(i + 1) * rvtw.PAGE_STORED] for i in range(full)]
            try: ok = ecc.check_many(pg) if pg else []      # one vectorised sweep (10x faster on a 28 MB project); same verdicts as ecc.check
            except AttributeError: ok = [ecc.check(q) for q in pg]      # older rvt-research without check_many
            bad = [i for i in range(full) if not ok[i]]
            last = d[full * rvtw.PAGE_STORED:]
            if last and (ecc.params(len(last)) is None or not ecc.check(last)): bad.append(full)
            if bad: errs.append('%s: ECC bad on %d page(s), first %d' % (n, len(bad), bad[0]))
            elif last and n.startswith(('Partitions/', 'Global/', 'Formats/')) and not _ecc_last_shape_ok(len(last)):      # c5x-opusupgrade 2026-11-30: see _ecc_last_shape_ok
                errs.append('%s: last ECC page size %d has a shape Revit never writes %s' % (n, len(last), ecc.params(len(last))))
            try:
                P = rvtw.Stream(d).payload
                if n.startswith('Partitions/'):
                    if len(P) < 40: continue        # tiny partition: the parser needs a 36-byte frame
                    if len(P) >= 44 and any(P[k] != 0 for k in _PART_HDR_ZERO) or len(P) >= 44 and P[36] != 101:      # c6x-rvtread 2026-11-12: 27 of the 44 header bytes of a partition payload are constant (26 x 0, byte 36 = 101) in all 12016 partitions of 11446 real+corpus files; a flip at offset 1 (page ECC re-stamped) is REFUSED by Revit 2024 (CorruptModelException) and no checksum noticed
                        errs.append('%s: the 44-byte partition header differs from every genuine file at a constant byte' % n)
                    _mem = wlpart.Partition(rvtw.Stream(d)).mem
                    if len(P) >= 44:      # c7x-fam2020 2026-11-14: header word at offset 18 follows the file's schema (same Global/Latest size gives the same value) and is equal in every partition of a file: 18 of 18 multi-partition genuine files (14 corpus projects + 4 sample files)
                        _w18 = struct.unpack_from('<I', P, 18)[0]
                        if _h18 and _w18 not in _h18.values(): errs.append('%s: the partition header differs from the other partitions of this file at offset 18' % n)
                        _h18[n] = _w18
                    for k, m in enumerate(_mem):
                        raw = bytes(m['raw']); crc, isz = struct.unpack('<II', P[m['pos']:m['end']][-8:])
                        if crc != zlib.crc32(raw) & 0xffffffff or isz != len(raw): errs.append('%s member %d: crc/size mismatch' % (n, k))
                        if k + 1 < len(_mem) and _mem[k + 1]['pos'] - m['end'] not in (32, 78, 220):
                            errs.append('%s member %d: %d bytes between it and the next member (the walker skipped a member it could not parse)' % (n, k, _mem[k + 1]['pos'] - m['end'])); break
                        if k + 1 < len(_mem) and _mem[k + 1]['pos'] - m['end'] >= 6 and struct.unpack_from('<I', P, m['end'] + 2)[0] != m['end'] - m['pos'] + 8:      # the frame behind each member repeats its compressed length + 8 (every gap of every partition of the real files); a restamped-ECC deflate corruption made the walker lose a member and nothing else noticed (7 of 40 flips)
                            errs.append('%s member %d: frame length does not match the member' % (n, k)); break
                    if not errs and sum(len(m['raw']) for m in _mem) < (96 << 20):
                        _strict = _first_member_record_sizes({n: type('E', (), {'data': d})()}) == {16}
                        _bad = _record_stamp_bad(b''.join(bytes(m['raw']) for m in _mem), _strict, struct.unpack_from('<I', P, 14)[0] if len(P) >= 44 else None)
                        if _bad == -3: errs.append('%s: the record count in the partition header does not match the first document (header damaged)' % n)
                        elif _bad == -2: errs.append('%s: a record is preceded by a length that is not the previous record body length (the 4-byte field before each record was damaged)' % n)
                        elif _bad == -1: errs.append('%s: the record walk fails (a record length or id field is damaged)' % n)
                        elif _bad is not None: errs.append('%s: record %d has a stamp that is not the Adler-32 of its body' % (n, _bad))
                else:
                    i = P.find(rvtw.GZ)
                    if i < 0: continue
                    do = zlib.decompressobj(-15); raw = do.decompress(P[i + 10:]); crc, isz = struct.unpack('<II', do.unused_data[:8])
                    if crc != zlib.crc32(raw) & 0xffffffff or isz != len(raw) & 0xffffffff: errs.append('%s: crc/size mismatch' % n)
            except Exception as ex: errs.append('%s: %s %s' % (n, type(ex).__name__, ex))
        errs += _rvt_meta_damage(lambda n_: S[n_].data if n_ in S else None)
        errs += _rvt_elemtable_damage(S, buf)
        errs += _rvt_history_damage(S)
        errs += _rvt_partitiontable_damage(S)
        errs += _rvt_endmarker_damage(S)
        errs += _rvt_partition_names_damage(S)
        errs += _rvt_cd_partition_link(S)
        return errs

    def snapshot(self, buf):
        import cfb
        c = cfb.CFB(buf)
        out = {'stream:' + k: _h(e.data) for k, e in c.streams().items()}
        out['meta:streams'] = repr(sorted(c.streams()))
        out['meta:sector'] = '%d' % c.major
        if self.elements_fn:
            out.update({'el:' + str(k): v for k, v in self.elements_fn(buf).items()})
        self._keys = set(out)
        self._idsets = (getattr(self, '_idsets', []) + [{int(k[3:]) for k in out if k.startswith('el:') and k[3:].lstrip('-').isdigit()}])[-2:]
        self._snapbufs = (getattr(self, '_snapbufs', []) + [bytes(buf)])[-2:]      # source, output (verify snapshots them in that order)
        return out

    def _elemtable_mismatch(self, bufs):
        """c7x-rvtread 107: Global/ElemTable row ids vs the element records the reader finds. The output may not have table-only or record-only ids beyond those the SOURCE already had (clean corpus: exact match in 3 of 4 files, 20 ids in one Snowdon file), so a writer bug (id added to the table without a record, or a record without a row) is refused. Skipped when the table layout is not recognised."""
        import struct as _s, zlib as _z, cfb, rvtw
        def tbl(b):
            st = cfb.CFB(b).streams()['Global/ElemTable']; P = bytes(rvtw.Stream(st.data).payload); i = P.find(rvtw.GZ)
            a = _z.decompressobj(-15).decompress(P[i + 10:]); n = _s.unpack_from('<I', a, 2)[0]
            RW, W = next(((rw, w) for rw, w in ((28, 4), (40, 8)) if 0 <= len(a) - 6 - rw * n < 64), (None, None))
            if RW is None and 0 <= len(a) - 6 - 28 * n:      # c7x-rvtread 112: 28-byte rows with a large trailer (real file, 37177 rows + 684 KB); accepted only if the ids match the reader's records
                RW, W = 28, 4
            if RW is None: return None
            rows = {int.from_bytes(a[6 + RW * q:6 + RW * q + W], 'little'): a[6 + RW * q:6 + RW * (q + 1)] for q in range(n)}
            R = _Rows(rows); R.counter = _et_counter(a, n, RW, W); R.episode = _et_episode(a, n, RW); R.cd = _cd_digest(b); return R
        try:
            ta, tb = tbl(bufs[0]), tbl(bufs[1]); ra, rb = self._idsets
        except Exception:
            return []
        if ta is None or tb is None or not ra or not rb: return []
        if len(ta & ra) < 0.95 * len(ta) or len(tb & rb) < 0.95 * len(tb): return []      # row layout guess does not line up with the records: do not judge
        bad = []
        # c1x-rvtread 2026-11-08: a row of an id present in both tables must be identical (locator/partition fields): 0 of 5638 existing rows differ in 14 of 14 writer scenes vs the 2024 seed; swapping the non-id fields of two rows or flipping one locator bit used to pass every check
        ch = [k for k in ta.rows.keys() & tb.rows.keys() if ta.rows[k] != tb.rows[k]]
        if ch: bad.append(('elemtable', '%d existing Global/ElemTable row(s) changed their locator fields (e.g. id %s)' % (len(ch), sorted(ch)[:3])))
        for m_ in _et_counter_bad(ta, tb) + _et_episode_bad(ta, tb): bad.append(('elemtable', m_))
        nd = _et_new_dangling(ta.rows, tb.rows)
        if nd: bad.append(('elemtable', '%d Global/ElemTable row(s) reference an id that is not in the table (new vs source; e.g. %s)' % (len(nd), sorted(nd)[:3])))
        new_t, new_r = (tb - rb) - (ta - ra), (rb - tb) - (ra - ta)
        if new_t: bad.append(('elemtable', '%d element id(s) in Global/ElemTable have no element record (e.g. %s)' % (len(new_t), sorted(new_t)[:3])))
        if new_r: bad.append(('elemtable', '%d element record(s) have no Global/ElemTable row (e.g. %s)' % (len(new_r), sorted(new_r)[:3])))
        return bad

    def _latest_unknown_ids(self, bufs):
        """c7x-rvtread 115: Global/Latest (2024+) keeps id lists ([count u32][ascending u64 ids]) per category; the output may not have list members (lists of >= 3 ids that start with a known element id) that are neither an element record id of the output nor were already unknown in the source (0 unknown ids in 148..170 lists of 8 corpus/writer files). 2021 files use 4-byte ids (same rule). Other layouts: nothing judged."""
        import struct as _s, zlib as _z, cfb, rvtw
        def unknown(b, known):
            S = cfb.CFB(b).streams(); P = bytes(rvtw.Stream(S['Global/Latest'].data).payload); i = P.find(rvtw.GZ)
            if i < 0: return set()
            raw = _z.decompressobj(-15).decompress(P[i + 10:])
            if len(raw) > 24 << 20: return set()
            out = set(); n = len(raw)
            for W, ch in ((8, 'Q'), (4, 'I')):      # 2024+ keep 8-byte ids, 2021 (measured, 112 lists) 4-byte ids; a layout counts only if it yields lists, the other width is then not scanned
                k = 0; found = 0
                while k + 4 + 3 * W <= n:
                    c = _s.unpack_from('<I', raw, k)[0]
                    if 3 <= c <= 60000 and k + 4 + W * c <= n and _s.unpack_from('<' + ch, raw, k + 4)[0] in known:
                        ids = _s.unpack_from('<%d%s' % (c, ch), raw, k + 4)
                        if ids[-1] < 1 << 40 and all(x < y for x, y in zip(ids, ids[1:])):
                            out.update((W, i) for i in ids if i not in known); found += 1; k += 4 + W * c; continue
                    k += 1
                if found >= 20: break
            return out
        try:
            ra, rb = self._idsets
            if not ra or not rb: return []
            ua, ub = unknown(bufs[0], ra), unknown(bufs[1], rb)
        except Exception:
            return []
        new = ub - ua
        return [('latest_ids', '%d id(s) in Global/Latest id-lists have no element record (e.g. %s)' % (len(new), sorted(i for _, i in new)[:3]))] if new else []

    def _name_mirror_broken(self, bufs):
        """c4x-opusyears 221 (WRITER-GOAL layer 5, mirror records): a family type and its FamSymSurrogate, and a loadable Family and its
        FamilySurrogate, carry the same name, and Revit renames both together (VM strict twins j208/j210/j213/j237). The writer co-renames
        them, but a raw new_bytes caller could rename one half; the declared-set compare would accept that. Refused: any pair whose names
        agree in the source and disagree in the output. Pairs already different in the source are left alone (no false refusal)."""
        try:
            from .rvt_elements import mirror_pairs
            pa, pb = mirror_pairs(bufs[0]), mirror_pairs(bufs[1])
        except MemoryError: raise
        except Exception as e: return [('name_mirror', 'the type/family name mirror check could not decode the files (%s): refused' % type(e).__name__)]
        bad = []
        for a, (sid, na, ns) in sorted(pa.items()):
            q = pb.get(a)
            if na == ns and q and q[0] == sid and q[1] != q[2]:
                bad.append(('name_mirror', 'element %d is named %r but its surrogate %d is named %r (both were %r in the source); Revit renames both together, a half rename is refused' % (a, q[1], sid, q[2], na)))
        return bad[:20]

    def _restored_unchanged(self, bufs):
        """c1x-opusadds 2026-11-23, WRITER-GOAL layer 1 PROVEN RULE: a Global/* stream whose stored bytes differ from the source while its
        decompressed content is identical (re-deflated / new post-trailer bytes only) is refused. Revit 2020 CorruptModel and 2022
        ArchiveException 105 on such outputs; restoring the source stored bytes made them open (VM, Autodesk rst_basic).
        Measured on 559 VM-judged pairs on disk (11-23): flags 9 VM FAILs, 0 escapes; deliberately STRICTER than Revit on 6 VM PASSes
        (unchanged Latest re-stored by pre-6069c45 lab writers, 2020 wall, 2021 x3, 2023 wall; one bit-flip experiment in
        ContentDocuments, 2026). No product output re-stores an unchanged Global stream, so the stricter refusals cost nothing."""
        import zlib as _z, cfb, rvtw
        try: sa, sb = (cfb.CFB(x).streams() for x in bufs)
        except Exception: return []      # container damage is judged elsewhere
        def dec(st):
            P = bytes(rvtw.Stream(st.data).payload); i = P.find(rvtw.GZ)
            return _z.decompressobj(-15).decompress(P[i + 10:]) if i >= 0 else None
        bad = []
        for n in sorted(k for k in sb if k.startswith('Global/') and k in sa and k not in rvtw.PLAIN):
            if bytes(sa[n].data) == bytes(sb[n].data): continue
            try: a, b = dec(sa[n]), dec(sb[n])
            except Exception: continue      # unreadable framing is judged by source_damage / verify
            if a is not None and a == b: bad.append(('restored_unchanged', '%s re-stored with unchanged content (stored bytes differ, decompressed bytes equal); a writer must keep the source stored bytes' % n))
        return bad

    @staticmethod
    def _deflate_final_type(data):
        """btype of the BFINAL block of a raw deflate stream (0 stored, 1 fixed, 2 dynamic); None when it cannot end in an EMPTY stored block
        (cheap exit: such a stream ends with LEN/NLEN 00 00 ff ff). Pure-Python walker, only run on that suffix."""
        if not data.endswith(b'\x00\x00\xff\xff'): return None
        pos = [0]
        def bits(n):
            v = 0
            for i in range(n): p = pos[0]; v |= ((data[p >> 3] >> (p & 7)) & 1) << i; pos[0] = p + 1
            return v
        def huff(lens):
            mx = max(lens) if lens else 0; cnt = [0] * (mx + 2); t = {}; code = 0; nxt = [0] * (mx + 2)
            for l in lens:
                if l: cnt[l] += 1
            for b in range(1, mx + 1): code = (code + cnt[b - 1]) << 1 if b > 1 else 0; nxt[b] = code
            for sym, l in enumerate(lens):
                if l: t[(l, nxt[l])] = sym; nxt[l] += 1
            return t
        def dec(t):
            c = l = 0
            while True:
                c = (c << 1) | bits(1); l += 1
                if (l, c) in t: return t[(l, c)]
                if l > 20: raise ValueError('bad huffman code')
        LE = [0] * 8 + [1] * 4 + [2] * 4 + [3] * 4 + [4] * 4 + [5] * 4 + [0]; DE = [0, 0, 0, 0] + [k // 2 for k in range(2, 28)]
        FL = huff([8] * 144 + [9] * 112 + [7] * 24 + [8] * 8); FD = huff([5] * 30)
        while True:
            final = bits(1); bt = bits(2)
            if bt == 0:
                pos[0] = (pos[0] + 7) & ~7; n = bits(16); bits(16); pos[0] += 8 * n
            elif bt == 3: raise ValueError('reserved block type')
            else:
                if bt == 1: lt, dt = FL, FD
                else:
                    hl = bits(5) + 257; hd = bits(5) + 1; hc = bits(4) + 4; o = [16, 17, 18, 0, 8, 7, 9, 6, 10, 5, 11, 4, 12, 3, 13, 2, 14, 1, 15]; cl = [0] * 19
                    for i in range(hc): cl[o[i]] = bits(3)
                    ct = huff(cl); L = []
                    while len(L) < hl + hd:
                        x = dec(ct)
                        if x < 16: L.append(x)
                        elif x == 16: L += [L[-1]] * (3 + bits(2))
                        elif x == 17: L += [0] * (3 + bits(3))
                        else: L += [0] * (11 + bits(7))
                    lt, dt = huff(L[:hl]), huff(L[hl:])
                while True:
                    x = dec(lt)
                    if x == 256: break
                    if x > 256: bits(LE[x - 257]); bits(DE[dec(dt)])
            if final: return bt

    def _stored_final(self, bufs):
        """c4x-opusadds 2026-11-23, VM-PROVEN (single-variable twins, only the deflate tail changed): a Global/* stream whose deflate ends in an
        empty STORED final block (01 00 00 ff ff) is a CorruptModelException / ArchiveException 105 in Revit (2020 + 2022 stored->fixed PASS,
        2021 fixed->stored CorruptModel; 8/8 VM FAIL vs 3/3 PASS on disk). Revit always ends with an empty FIXED final block."""
        import cfb, rvtw
        try: sa, sb = (cfb.CFB(x).streams() for x in bufs)
        except Exception: return []
        bad = []
        for n in sorted(k for k in sb if k.startswith('Global/') and k not in rvtw.PLAIN):
            if n in sa and bytes(sa[n].data) == bytes(sb[n].data): continue
            try:
                P = bytes(rvtw.Stream(sb[n].data).payload); i = P.find(rvtw.GZ)
                if i < 0: continue
                import zlib as _z
                do = _z.decompressobj(-15); do.decompress(P[i + 10:]); end = len(P) - len(do.unused_data)
                if self._deflate_final_type(P[i + 10:end]) == 0: bad.append(('stored_final', '%s deflate ends with an empty STORED final block (Revit ends with an empty fixed block; VM CorruptModel)' % n))
            except Exception: continue      # unreadable framing is judged by source_damage / verify
        return bad

    def _lastpage_resized(self, bufs):
        """c5x-opusupgrade 2026-11-30, VM-PROVEN escape of the size-only rule (_ecc_last_shape_ok): single-variable twins (only one Global
        stream re-stored, identical content, only the last ECC page size varies) crash Revit at sizes the shape rule accepts: 2025 DIT
        1341 (9,65,165) and 1349 (9,65,166), 2026 DIT 1390 (9,65,171), while Revit's own sizes and some others pass (2025 1350, 1430).
        Revit's size choice is data dependent and not modelled. Product writers never pick a new size (they keep the source's last page
        or pad to whole pages), so: a stream present in the source whose bytes changed must keep the source's last-page size or end on
        whole pages. Opt out (lab writers only): SAVEGATE_RVT_LASTPAGE_KEEP=0."""
        import os, cfb, rvtw
        if os.environ.get('SAVEGATE_RVT_LASTPAGE_KEEP', '1') == '0': return []
        try: sa, sb = (cfb.CFB(x).streams() for x in bufs)
        except Exception: return []
        bad = []
        for n in sorted(k for k in sb if k.startswith(('Partitions/', 'Global/', 'Formats/')) and k in sa):
            a = bytes(sa[n].data); b = bytes(sb[n].data)
            if a == b: continue
            PS = getattr(rvtw, 'PAGE_STORED', 65249); na = len(a) % PS; nb = len(b) % PS      # format constant (stored bytes per ECC page); stubbed rvtw modules in synthetic tests lack it
            if nb == na or nb == 0: continue
            bad.append(('lastpage_resized', '%s last ECC page size changed %d -> %d (Revit accepts only its own data-dependent choice; keep the source size or pad to whole pages)' % (n, na, nb)))
        return bad

    def _latest_future_ids(self, bufs):
        """c6x-opusfams 2026-11-25 (OPUS-FAMS 16): Global/Latest may not GAIN a value just above the output's own ElemTable id counter
        (counter+1 .. counter+2^16, at any byte offset; a 2^20 window hit a coincidental 2490337 in 6 VM-PASS 4-byte-id adds): no element can have that id, so it is a dangling registration. Found in research
        transplants whose byte-minimal hunks left witness ids un-remapped, inside records the count-prefixed list scan (latest_ids) does not
        parse (lf25: 1545202 x3, missed by latest_ids). Multiset difference vs the source, so ids the source already carries never count."""
        import zlib as _z, struct as _s, collections as _c, cfb, rvtw
        try:
            import numpy as np
            def gz(S, n):
                P = bytes(rvtw.Stream(S[n].data).payload); i = P.find(rvtw.GZ); return _z.decompressobj(-15).decompress(P[i + 10:])
            sa, sb = (cfb.CFB(x).streams() for x in bufs)
            if 'Global/Latest' not in sb or 'Global/Latest' not in sa or 'Global/ElemTable' not in sb: return []
            if bytes(sa['Global/Latest'].data) == bytes(sb['Global/Latest'].data): return []
            et = gz(sb, 'Global/ElemTable'); n = _s.unpack_from('<I', et, 2)[0]
            RW = 40 if len(et) - 6 - 40 * n == 24 else 28 if len(et) - 6 - 28 * n == 19 else None
            if RW is None: return []
            W = 8 if RW == 40 else 4; ctr = _et_counter(et, n, RW, W)
            if not ctr: return []
            lo, hi = ctr + 1, ctr + (1 << 16); dt = '<u8' if W == 8 else '<u4'
            def vals(raw):
                c = _c.Counter()
                for k in range(W):
                    m = (len(raw) - k) // W
                    if m <= 0: continue
                    v = np.frombuffer(raw, dtype=dt, count=m, offset=k); v = v[(v >= lo) & (v <= hi)]
                    c.update(int(x) for x in v)
                return c
            new = vals(gz(sb, 'Global/Latest')) - vals(gz(sa, 'Global/Latest'))
        except Exception: return []      # unreadable framing is judged by source_damage / verify
        if not new: return []
        return [('latest_future_ids', 'Global/Latest gained %d reference(s) to ids above the ElemTable id counter %d (no such element can exist), e.g. %s' % (sum(new.values()), ctr, sorted(new)[:3]))]

    def _frozen_streams(self, bufs, allow):
        """c1x-rvtread 2026-11-08: the DECOMPRESSED Global/PartitionTable, Global/History, Global/DocumentIncrementTable, Formats/Latest (schema; 5 of 6 restamped flips accepted before) and Global/ContentDocuments must be identical in source and output (38/38, 33/33, 33/33 and, for Formats/Latest and ContentDocuments, 38/38 all 2024 scenes incl. Revit-resaved writer scenes vs the 2024 seed; a single-bit flip with a restamped gzip CRC was accepted 7/7 and 11/11 before). A writer op that needs to change one declares it in manifest['allow_changed_streams']."""
        import zlib as _z, cfb, rvtw
        def dec(b, n):
            P = bytes(rvtw.Stream(cfb.CFB(b).streams()[n].data).payload); i = P.find(rvtw.GZ)
            return _z.decompressobj(-15).decompress(P[i + 10:])
        bad = []
        for n in ('Global/PartitionTable', 'Global/History', 'Global/DocumentIncrementTable', 'Formats/Latest', 'Global/ContentDocuments'):
            if n in allow: continue
            try: a, b = dec(bufs[0], n), dec(bufs[1], n)
            except Exception: continue      # unreadable framing is judged by source_damage / verify
            if a != b: bad.append(('frozen_stream', '%s content differs from the source (%d -> %d bytes); no writer operation changes it' % (n, len(a), len(b))))
        return bad

    def _empty_members(self, bufs):
        """c2x-opusadds 2026-12-03 q67: a partition member that inflates to 0 bytes is CorruptModel in Revit 2025 (VM c2x-q62j: delete of a
        writer-added floor emptied its member). 0 empty members in 103493 members of the local corpus (q70). Rule, independent of what the
        writer declares: a changed partition may not have more empty members than the source has."""
        try:
            import cfb, rvtw, wlpart
            sa, sb = (cfb.CFB(x).streams() for x in bufs); bad = []
            for k in sb:
                if not k.startswith('Partitions/') or (k in sa and sa[k].data == sb[k].data): continue
                try:
                    eb = [i for i, m in enumerate(wlpart.Partition(rvtw.Stream(sb[k].data)).mem) if not len(m['raw'])]
                    if not eb: continue
                    ea = sum(1 for m in wlpart.Partition(rvtw.Stream(sa[k].data)).mem if not len(m['raw'])) if k in sa else 0
                except Exception: continue      # unparseable partitions are refused by the member/CRC rules
                if len(eb) > ea: bad.append(('empty_member', '%s member(s) %s inflate to 0 bytes (source has %d empty): Revit refuses such files (VM CorruptModel)' % (k, eb[:6], ea)))
            return bad
        except ImportError: return []
    def _header_ids(self, bufs):
        """c5x-rvttype 2026-11-14: in a CHANGED partition stream every element header must carry the same id as its record (H[i][0] == R[i][0]): 2360791 records of 18 Autodesk 2024-2026 files, 0 exceptions. A duplicate-type output whose new element header carried another id (1542917 -> 1542924, record and ElemTable row unchanged) was ACCEPTED."""
        try:
            import cfb, rvtw
            _d = os.environ.get('SAVEGATE_RVTX_DIR') or os.path.expanduser('~/src/rvt-extract')
            if _d not in sys.path: sys.path.append(_d)
            import rvt2text as T, rvtx.partition as PT
            sa, sb = (cfb.CFB(x).streams() for x in bufs); bad = []
            for k in sb:
                if not k.startswith('Partitions/') or (k in sa and sa[k].data == sb[k].data): continue
                try: ds = PT.parse_joined(bytes(T.joined(bytes(sb[k].data))), 8)
                except Exception: continue
                for d in ds:
                    if len(d['H']) == len(d['R']):
                        n = sum(1 for h, r in zip(d['H'], d['R']) if h[0] != r[0])
                        if n: bad.append(('header_id', '%s: %d element header(s) carry an id different from their record (e.g. %d)' % (k, n, next(h[0] for h, r in zip(d['H'], d['R']) if h[0] != r[0]))))
            try:      # c5x-rvttype 2026-11-14: a record the partition parser finds in the OUTPUT but not in the source must have an ElemTable row (the reader's own element set comes FROM the table, so orphan records were invisible: a dup-type output with no ElemTable rows was accepted)
                import struct as _s, zlib as _z
                def _tids(buf, S):
                    P = bytes(rvtw.Stream(S['Global/ElemTable'].data).payload); i = P.find(rvtw.GZ); a_ = _z.decompressobj(-15).decompress(P[i + 10:]); n_ = _s.unpack_from('<I', a_, 2)[0]
                    if 0 <= len(a_) - 6 - 40 * n_ < 64 or rvtw.elemtable_id_width(a_) == 8: return {_s.unpack_from('<Q', a_, 6 + 40 * q)[0] for q in range(n_)}      # c3x-opusjudge 262: also 2024+ families (600-byte trailer)
                    return None
                tb_ = _tids(bufs[1], sb)
                if tb_ is not None:
                    for k in sb:
                        if not k.startswith('Partitions/') or (k in sa and sa[k].data == sb[k].data): continue
                        try:
                            rb_ = {r[0] for d in PT.parse_joined(bytes(T.joined(bytes(sb[k].data))), 8) for r in d['R']}
                            ra_ = {r[0] for d in PT.parse_joined(bytes(T.joined(bytes(sa[k].data))), 8) for r in d['R']} if k in sa else set()
                        except Exception: continue
                        orphan = sorted(i for i in rb_ - ra_ if i > 0 and i not in tb_)
                        if orphan: bad.append(('header_id', '%s: %d new element record(s) have no Global/ElemTable row (e.g. %d)' % (k, len(orphan), orphan[0])))
            except Exception: pass
            return bad
        except Exception: return []

    def _record_identity(self, bufs, manifest):
        """c7x-fam2020 11-14 (item 300): with a modify-only edit declared (el:<id> list, no add/delete), every partition record whose id is NOT declared must be byte-identical
        in the output, and no record may appear or vanish. Closes the 'undecoded record bit flip' escape (35 of 40 random flips were accepted) without any writer opt-in.
        Writer outputs checked: parameter and move edits change exactly the declared record (4 of 4 pairs). Partitions that do not parse on either side are skipped."""
        if not (manifest.get('modified') or manifest.get('deleted') or manifest.get('added')): return []
        adds = bool(manifest.get('added'))      # an add may create records of any id (a view adds sub-elements), but must not touch or drop an existing one: Revit-validated ADD outputs (wall, view) add only new H/R/Z records, 0 changed (3 pairs)
        want = set()
        for x in list(manifest.get('modified') or ()) + list(manifest.get('deleted') or ()) + list(manifest.get('added') or ()):
            t = str(x).split(':')[-1]
            if t.isdigit(): want.add(int(t))
            else: return []      # a declared non-element target: stay with the old behaviour
        import cfb, rvtw
        _d = os.environ.get('SAVEGATE_RVTX_DIR') or os.path.expanduser('~/src/rvt-extract')
        if _d not in sys.path: sys.path.append(_d)
        try:
            import rvt2text as T, rvtx.partition as PT
        except ImportError: return []      # reader library not installed: this extra check cannot run (the older checks still do)
        sa, sb = (cfb.CFB(x).streams() for x in bufs)
        def recs(st):
            j = bytes(T.joined(bytes(st.data)))
            for W in (8, 4):
                try: ds = PT.parse_joined(j, W)
                except Exception: continue
                if ds and sum(len(d['R']) for d in ds) > 3: return _rec_keys(ds), PT.serialize(ds, W)[0] == j      # second value: the A (previous length) and stamp (adler) fields are canonical
            return None
        bad = []
        for k in sa.keys() | sb.keys():
            if not k.startswith('Partitions/') or k not in sa or k not in sb or sa[k].data == sb[k].data: continue
            try: A = recs(sa[k])
            except Exception: continue      # the source itself does not parse: nothing to compare
            if A is None: continue
            A, canon_a = A
            try: B = recs(sb[k])
            except Exception as ex: B = None; _why = type(ex).__name__
            if B is not None:
                B, canon_b = B
                if canon_a and not canon_b: bad.append(('record_identity', '%s: previous-length (A) or stamp fields of the output records are not canonical (the source is)' % k))
            if B is None:      # the source parsed but the output does not: a damaged length or id field (seed 20 of the flip test raised struct.error and was waved through)
                bad.append(('record_identity', '%s parses in the source but not in the output' % k)); continue
            diff = {i for i in A.keys() | B.keys() if A.get(i) != B.get(i)}
            _hp = {int(x): v for x, v in (manifest.get('header_parent_drops') or {}).items()}      # c2x-opusmoves: a delete survivor's H record may lose exactly the deleted ids from its parent lists (byte-exact check), nothing else
            _gone = {int(str(x).split(':')[-1]) for x in manifest.get('deleted') or ()}
            diff = {i for i in diff if not (i[0] == 'H' and i[2] in _hp and set(_hp[i[2]]) <= _gone and i in A and i in B and _hl_parent_drop_ok(A[i], B[i], _hp[i[2]]))}
            und = sorted(i[2] for i in diff if i[2] not in want and not (adds and i not in A))
            if und: bad.append(('record_identity', '%s: %d record(s) changed, added or removed that are not declared (ids %s)' % (k, len(und), und[:5])))
        return bad

    def extra_checks(self, manifest):
        """Opt-in (manifest['dirty_members'] = {stream: [member idx]} from the writer): the partition members whose decompressed bytes differ
        between source and output must be a SUBSET of the declared ones (the writer's dirty flag over-reports re-cut members), and the member count unchanged. Closes undeclared (container-clean) flips in
        every other member; a flip inside a declared member still needs a byte-span map. Without the field nothing changes."""
        dm = manifest.get('dirty_members')
        bufs = getattr(self, '_verify_bufs', None) or getattr(self, '_snapbufs', ())
        pre = (self._elemtable_mismatch(bufs) + self._latest_unknown_ids(bufs)) if len(bufs) == 2 and len(getattr(self, '_idsets', ())) == 2 else []
        if len(bufs) == 2: pre = pre + self._frozen_streams(bufs, manifest.get('allow_changed_streams', ()))
        if len(bufs) == 2: pre = pre + self._restored_unchanged(bufs)
        if len(bufs) == 2: pre = pre + self._latest_future_ids(bufs)
        if len(bufs) == 2: pre = pre + self._stored_final(bufs)
        if len(bufs) == 2: pre = pre + self._lastpage_resized(bufs)
        if len(bufs) == 2 and self.elements_fn: pre = pre + self._name_mirror_broken(bufs)      # c4x-opusyears 221
        if len(bufs) == 2 and manifest.get('modified') and not manifest.get('added') and not manifest.get('deleted') and 'Global/Latest' not in manifest.get('allow_changed_streams', ()):      # c7x-fam2020 11-14: modify-only edit never changes Global/Latest (byte-identical in 10 of 10 same-source real modify pairs); closes the +16 zero append that ECC and the gzip check cannot see (Revit 2021/2024 refuse it)
            try:
                import cfb as _c
                _a, _b = (_c.CFB(x).streams() for x in bufs)
                if 'Global/Latest' in _a and 'Global/Latest' in _b and bytes(_a['Global/Latest'].data) != bytes(_b['Global/Latest'].data): pre = pre + [('latest_bytes', 'Global/Latest differs from the source though the edit only modifies elements')]
                _al = manifest.get('allow_changed_streams', ())      # item 316: every other non-partition stream too (raw bytes, so a tail append after a gzip member is seen): 0 differing streams in 6 of 6 real modify pairs
                for _k in sorted(_a.keys() | _b.keys()):
                    if _k.startswith('Partitions/') or _k == 'Global/Latest' or _k in _al or _k in manifest.get('frozen_except', ()): continue
                    if _k not in _a or _k not in _b or bytes(_a[_k].data) != bytes(_b[_k].data): pre = pre + [('stream_bytes', '%s differs from the source though the edit only modifies elements' % _k)]
            except Exception: pass
        if len(bufs) == 2 and (manifest.get('added') or manifest.get('deleted')) and 'Global/Latest' not in manifest.get('allow_changed_streams', ()):      # c7x-fam2020 11-14 item 315: add/delete keep the Global/Latest stream SIZE (padding absorbs the id-list change): 100+ writer and Revit-own add outputs over 20 sources, 0 size changes; a +16 append changes it
            try:
                import cfb as _c
                _a, _b = (_c.CFB(x).streams() for x in bufs)
                if 'Global/Latest' in _a and 'Global/Latest' in _b and len(_a['Global/Latest'].data) != len(_b['Global/Latest'].data): pre = pre + [('latest_size', 'Global/Latest changed size (%d -> %d) though add/delete never resizes it' % (len(_a['Global/Latest'].data), len(_b['Global/Latest'].data)))]
            except Exception: pass
        if len(bufs) == 2 and (manifest.get('modified') or manifest.get('deleted')) and not manifest.get('added'):      # c7x-fam2020 11-14 item 322: the writer re-cuts a changed partition at the SAME payload length (zero padding absorbs the difference): 35 of 35 changed partitions of real modify/delete outputs. Zero bytes appended to a partition payload are invisible to the reader (they follow the last gzip member), so the length is the only handle. Add edits may grow a partition (1 of 53 did) and are not judged here.
            try:
                import cfb as _c, rvtw as _w
                _a, _b = (_c.CFB(x).streams() for x in bufs)
                for _k in sorted(_a.keys() & _b.keys()):
                    if not _k.startswith('Partitions/') or _k in manifest.get('allow_changed_streams', ()) or bytes(_a[_k].data) == bytes(_b[_k].data): continue
                    _la, _lb = len(_w.Stream(_a[_k].data).payload), len(_w.Stream(_b[_k].data).payload)
                    if _la != _lb: pre = pre + [('partition_size', '%s payload length changed (%d -> %d) though the edit never resizes a partition' % (_k, _la, _lb))]
            except Exception: pass
        if len(bufs) == 2 and (manifest.get('modified') or manifest.get('deleted')) and not manifest.get('added'):      # c7x-fam2020 11-15 item 367: the framing record in front of each gzip member carries lengths and content-derived fields; a changed record needs a changed member next to it (genuine mark and door+tag-delete pairs: 13 differing records, 0 without a differing neighbour member); Revit 2024 did not open a file with one flipped byte in an otherwise untouched record (gap3), the gate accepted it
            try:
                import cfb as _c, rvtw as _w, wlpart as _wl
                _a, _b = (_c.CFB(x).streams() for x in bufs)
                for _k in sorted(_a.keys() & _b.keys()):
                    if not _k.startswith('Partitions/') or _k in manifest.get('allow_changed_streams', ()) or bytes(_a[_k].data) == bytes(_b[_k].data): continue
                    _sa, _sb = _w.Stream(_a[_k].data), _w.Stream(_b[_k].data); _pa, _pb = _wl.Partition(_sa), _wl.Partition(_sb)
                    if len(_pa.mem) != len(_pb.mem) or len(_pa.gaps) != len(_pb.gaps): continue      # re-chunked: other rules
                    _mb = lambda _s, _p, _i: bytes(_s.payload[_p.mem[_i]['pos']:_p.mem[_i]['end']])
                    _md = {_i for _i in range(len(_pa.mem)) if _mb(_sa, _pa, _i) != _mb(_sb, _pb, _i)}
                    _bad = [_i for _i in range(len(_pa.gaps)) if bytes(_pa.gaps[_i]) != bytes(_pb.gaps[_i]) and not ({_i - 1, _i, _i + 1} & _md)]
                    if _bad: pre = pre + [('gap_framing', '%s: framing record(s) %s changed though no neighbouring member did' % (_k, _bad[:5]))]
            except Exception: pass
        if len(bufs) == 2 and os.environ.get('SAVEGATE_FRAME_MODEL', '1') == '1': pre = pre + self._frame_model(bufs)      # c9x-codexfeed 2026-11-27, see _frame_model
        if len(bufs) == 2 and (manifest.get('modified') or manifest.get('deleted')) and not manifest.get('added'):      # c3x-rvtread 388: header-list entries of elements the op does not name stay byte-identical (0 changed on 5 rename, 2 no-edit, 1 move, 1 delete real pairs; 8 of 8 flips refused)
            try:
                _x = [k for kind in ('modified', 'deleted') for k in manifest.get(kind, ())]
                _d = {k if isinstance(k, int) else int(k[3:]) for k in _x if isinstance(k, int) or (isinstance(k, str) and k.startswith('el:') and k[3:].isdigit())}
                if _d and len(_d) == len(_x):      # every declared id understood, else stay silent
                    _ea, _eb = _hl_entries(bufs[0]), _hl_entries(bufs[1])
                    _gone = {k if isinstance(k, int) else int(k[3:]) for k in manifest.get('deleted', ()) if isinstance(k, int) or (isinstance(k, str) and k[3:].isdigit())}
                    _hp = {int(k): [int(i) for i in v] for k, v in (manifest.get('header_parent_drops') or {}).items()}      # c2x-opusmoves: a survivor whose header parent lists lose deleted ids (exactly that, nothing else) is explained
                    _hpok = {k for k, v in _hp.items() if v and set(v) <= _gone and k in _ea and k in _eb and _hl_parent_drop_ok(_ea[k], _eb[k], v)}
                    _ba = _hl_bad(_ea, _eb, _d | _hpok)
                    if self.elements_fn and not _ba:      # item 392: a DECLARED id whose header-list entry changed must be an element whose decoded content changed too (8 of 8 entry flips on a declared id were accepted otherwise)
                        _la, _lb = self.elements_fn(bufs[0]), self.elements_fn(bufs[1])
                        _ba = sorted(k for k in _d if k not in _hpok and _ea.get(k) != _eb.get(k) and k in _ea and k in _eb and _la.get(k) == _lb.get(k))
                    if _ba: pre = pre + [('header_list', 'header-list entries of %d id(s) changed without a declared edit that explains them (ids %s)' % (len(_ba), _ba[:5]))]
            except Exception: pass
        if len(bufs) == 2 and (manifest.get('added') or manifest.get('deleted') or manifest.get('modified')):      # c7x-fam2020 11-15 item 369: framing records of a changed partition stay self-consistent: u32 at +2 and +20 = adjacent member length + 8 (0 bad in 598 modify and 3 add partitions, 2024+2025), and every column constant across the SOURCE's 32-byte records keeps that value in the output; closes the add-edit side of gap_framing (Revit 2024 refused a flipped framing byte)
            try:
                import cfb as _c, rvtw as _w, wlpart as _wl, struct as _st
                _a, _b = (_c.CFB(x).streams() for x in bufs)
                for _k in sorted(_a.keys() & _b.keys()):
                    if not _k.startswith('Partitions/') or _k in manifest.get('allow_changed_streams', ()) or bytes(_a[_k].data) == bytes(_b[_k].data): continue
                    _sa, _sb = _w.Stream(_a[_k].data), _w.Stream(_b[_k].data); _pa, _pb = _wl.Partition(_sa), _wl.Partition(_sb)
                    _ga = [bytes(g) for g in _pa.gaps if len(g) == 32]
                    _cc = [j for j in range(32) if len(_ga) > 20 and len({g[j] for g in _ga}) == 1]
                    _bad = []
                    for _i in range(1, len(_pb.mem) - 1):
                        _g = bytes(_pb.gaps[_i])
                        if len(_g) != 32: continue
                        _f = _st.unpack('<HIHIIIIII', _g); _m, _n = _pb.mem[_i], _pb.mem[_i + 1]
                        if _f[1] != _m['end'] - _m['pos'] + 8 or _f[5] != _n['end'] - _n['pos'] + 8 or any(_g[j] != _ga[0][j] for j in _cc): _bad.append(_i)
                    import hashlib as _hl      # item 371: Revit 2024 refused 2 of 3 add outputs with a flipped content-derived framing byte (col 12) that the length rules cannot see; a framing record between two members that both exist unchanged (consecutive) in the source must equal the source's record: 0 differences over 2580 matched pairs (wall add 1566, view add 1005, plus modify)
                    _h = lambda _s, _p: [_hl.md5(bytes(_s.payload[_m['pos']:_m['end']])).digest() for _m in _p.mem]
                    _ha, _hb = _h(_sa, _pa), _h(_sb, _pb); _d = {(_ha[_i], _ha[_i + 1]): bytes(_pa.gaps[_i]) for _i in range(len(_ha) - 1) if _i < len(_pa.gaps)}
                    _bad += [_j for _j in range(min(len(_hb) - 1, len(_pb.gaps))) if _d.get((_hb[_j], _hb[_j + 1])) not in (None, bytes(_pb.gaps[_j]))]
                    if _bad: pre = pre + [('gap_derived', '%s: %d framing record(s) inconsistent with their members or with the constant fields of the source (first %s)' % (_k, len(_bad), _bad[:5]))]
            except Exception: pass
        if len(bufs) == 2 and (manifest.get('added') or manifest.get('deleted') or manifest.get('modified')):      # c7x-fam2020 11-15 item 375: the 44-byte header in front of the first gzip member holds a framing record (offset 12, u32 at +28 = first member length + 8); 43 of 44 one-bit flips were accepted by every other check. In the 4 genuine pairs (mark, delete, wall add, view add) only offsets 14, 24-25, 28-29, 32-34 ever change, and the whole header is equal when the first member is unchanged
            try:
                import cfb as _c, rvtw as _w, wlpart as _wl, struct as _st
                _a, _b = (_c.CFB(x).streams() for x in bufs)
                for _k in sorted(_a.keys() & _b.keys()):
                    if not _k.startswith('Partitions/') or _k in manifest.get('allow_changed_streams', ()) or bytes(_a[_k].data) == bytes(_b[_k].data): continue
                    _sa, _sb = _w.Stream(_a[_k].data), _w.Stream(_b[_k].data); _pa, _pb = _wl.Partition(_sa), _wl.Partition(_sb)
                    _ha, _hb = bytes(_sa.payload[:44]), bytes(_sb.payload[:44])
                    if len(_ha) < 44 or len(_hb) < 44 or not _pa.mem or not _pb.mem or _pa.mem[0]['pos'] != 44 or _pb.mem[0]['pos'] != 44: continue
                    _m0 = lambda _s, _p: bytes(_s.payload[_p.mem[0]['pos']:_p.mem[0]['end']])
                    _free = set(range(14, 18)) | set(range(24, 36))
                    _why = None
                    if _st.unpack('<I', _hb[28:32])[0] != _pb.mem[0]['end'] - _pb.mem[0]['pos'] + 8: _why = 'length field at +28 is not the first member length + 8'
                    elif any(_ha[_j] != _hb[_j] for _j in range(44) if _j not in _free): _why = 'fixed header bytes differ from the source'
                    elif _ha != _hb and _m0(_sa, _pa) == _m0(_sb, _pb) and not (manifest.get('deleted') and not manifest.get('added') and _ha[:14] == _hb[:14] and _ha[18:] == _hb[18:] and _st.unpack('<I', _hb[14:18])[0] < _st.unpack('<I', _ha[14:18])[0]): _why = 'header changed though the first member did not'
                    if _why: pre = pre + [('part_header', '%s: %s' % (_k, _why))]
            except Exception: pass
        if len(bufs) == 2 and (manifest.get('added') or manifest.get('deleted') or manifest.get('modified')):      # c7x-fam2020 11-15 item 353: bytes after the last gzip member of a changed partition = the source's own tail followed by zeros only (3 of 3 Revit-validated add/modify/delete pairs); a 0xff flip inside that zero part passed every other check and Revit 2024 did not open it (2 of 2 so far)
            try:
                import cfb as _c, rvtw as _w, wlpart as _wl
                _a, _b = (_c.CFB(x).streams() for x in bufs)
                for _k in sorted(_a.keys() & _b.keys()):
                    if not _k.startswith('Partitions/') or _k in manifest.get('allow_changed_streams', ()) or bytes(_a[_k].data) == bytes(_b[_k].data): continue
                    if not partition_tail_ok(bytes(_a[_k].data), bytes(_b[_k].data)): pre = pre + [('partition_tail', '%s: bytes after its last gzip member are not the source tail followed by zeros' % _k)]
            except Exception: pass
        if len(bufs) == 2 and (manifest.get('added') or manifest.get('deleted')):      # c7x-fam2020 11-14 item 321: add/delete change only Global/ElemTable, Global/Latest and partitions in the 5 real writer add/delete pairs (Revit-own add re-saves change many more, they never reach an in-place save); every other stream must stay raw identical, so a tail append is seen
            try:
                import cfb as _c
                _a, _b = (_c.CFB(x).streams() for x in bufs); _al = manifest.get('allow_changed_streams', ())
                for _k in sorted(_a.keys() | _b.keys()):
                    if _k.startswith('Partitions/') or _k in ('Global/Latest', 'Global/ElemTable') or _k in _al or _k in manifest.get('frozen_except', ()): continue
                    if _k not in _a or _k not in _b or bytes(_a[_k].data) != bytes(_b[_k].data): pre = pre + [('stream_bytes', '%s differs from the source though add/delete never touches it' % _k)]
            except Exception: pass
        if len(bufs) == 2 and bytes(bufs[0][:8]) == bytes(bufs[1][:8]) == b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1':      # c7x-fam2020 11-14 item 332: CFB header bytes 0..44 (CLSID, version, byte order, shifts) and 52..60 (transaction signature, mini cutoff) are identical in 3 of 3 Revit-validated source/output pairs (only dir start, mini-FAT start and DIFAT differ); a 1-bit flip in the CLSID was accepted by every other check
            if bytes(bufs[0][:44]) != bytes(bufs[1][:44]) or bytes(bufs[0][52:60]) != bytes(bufs[1][52:60]): pre = pre + [('cfb_header', 'CFB header fields (CLSID, version, shifts, mini cutoff) differ from the source though an edit never changes them')]
            try:      # same for EVERY directory entry (name, type, colour, tree links, CLSID, state bits, times: bytes 0..116; start sector and size are checked elsewhere): identical in 3 of 3 Revit-validated pairs (32 entries each); cfbflip accepted 397+ of 512 1-bit flips in the first directory sector
                import cfb as _c
                _d = [_c.CFB(bytes(_b)).entries for _b in bufs]
                if len(_d[0]) != len(_d[1]) or any(x.raw[:116] != y.raw[:116] for x, y in zip(*_d)): pre = pre + [('cfb_dir_entry', 'a CFB directory entry (name, type, tree links, CLSID, state, times) differs from the source though an edit never changes them')]
            except Exception: pass
        if len(bufs) == 2: pre = pre + self._record_identity(bufs, manifest)
        if len(bufs) == 2: pre = pre + self._header_ids(bufs)
        if len(bufs) == 2 and os.environ.get('SAVEGATE_RVT_EMPTY_MEMBER', '1') != '0': pre = pre + self._empty_members(bufs)
        if dm is None or len(bufs) != 2: return pre
        import cfb, rvtw, wlpart
        sa, sb = (cfb.CFB(x).streams() for x in bufs)
        bad = list(pre)
        if manifest.get('frozen_streams'):      # opt-in (writer, move/rotate/set_string): no non-partition stream may change at all
            for k in sa.keys() | sb.keys():
                if k.startswith('Partitions/') or k in manifest.get('frozen_except', ()): continue
                if k not in sa or k not in sb or sa[k].data != sb[k].data: bad.append(('frozen_stream', '%s differs though this edit never touches it' % k))
        if 'Global/ElemTable' in manifest.get('frozen_except', ()) and manifest.get('deleted') and 'Global/ElemTable' in sa and 'Global/ElemTable' in sb and sa['Global/ElemTable'].data != sb['Global/ElemTable'].data:      # delete: the decoded element table must be the source's with exactly the deleted ids' rows removed and the count lowered (measured on a 3-element delete: kept rows identical, trailer identical)
            import struct as _s, zlib as _z
            def _et(st):
                P = bytes(rvtw.Stream(st.data).payload); i = P.find(rvtw.GZ); return _z.decompressobj(-15).decompress(P[i + 10:])
            try:
                a, b = _et(sa['Global/ElemTable']), _et(sb['Global/ElemTable']); n = _s.unpack_from('<I', a, 2)[0]
                RW, W = next(((rw, w) for rw, w in ((28, 4), (40, 8)) if 0 <= len(a) - 6 - rw * n < 64), (None, None))      # row width by a small trailer remainder (24 bytes measured on 2024 HVAC)
                ids = set()
                for x in manifest['deleted']:
                    try: ids.add(int(str(x).split(':')[-1]))
                    except ValueError: pass
                if RW is None and 0 <= len(a) - 6 - 28 * n: RW, W = 28, 4      # c7x-rvtread 113: 28-byte rows + a large trailer (real file); the trailer is kept verbatim in exp, so a wrong guess can only refuse
                if RW is None: bad.append(('elemtable', 'source element table layout not recognised'))
                else:
                    rows = [a[6 + RW * q:6 + RW * q + RW] for q in range(n)]; keep = [r for r in rows if int.from_bytes(r[:W], 'little') not in ids]
                    exp = a[:2] + _s.pack('<I', len(keep)) + b''.join(keep) + a[6 + RW * n:]
                    if b != exp: bad.append(('elemtable', 'Global/ElemTable differs from the source with only the deleted rows removed'))
            except Exception as e: bad.append(('elemtable', 'element table not comparable: %s' % type(e).__name__))
        if 'Global/Latest' in manifest.get('frozen_except', ()) and manifest.get('deleted') and 'Global/Latest' in sa and 'Global/Latest' in sb:      # delete: Global/Latest may change ONLY by dropping the deleted ids from its id-lists (Revit's own Delete; c4x-rvtdiff)
            try:
                import zlib as _z, genlib2
                def _lt(st):
                    P = bytes(rvtw.Stream(st.data).payload); i = P.find(rvtw.GZ); return _z.decompressobj(-15).decompress(P[i + 10:])
                a, b = _lt(sa['Global/Latest']), _lt(sb['Global/Latest'])
                ids = {int(str(x).split(':')[-1]) for x in manifest['deleted'] if str(x).split(':')[-1].isdigit()}
                if b != genlib2.apply_ops(a, genlib2.registry_remove(a, ids, None)): bad.append(('latest_delete', 'Global/Latest differs from the source by more than the deleted ids dropped from its id-lists'))
            except Exception as e: bad.append(('latest_delete', 'Global/Latest not comparable: %s' % type(e).__name__))
        for k in sa.keys() | sb.keys():
            if not k.startswith('Partitions/'): continue
            if k not in sa or k not in sb: bad.append(('dirty_members', k + ' present on one side only')); continue
            if sa[k].data == sb[k].data: continue
            A = wlpart.Partition(rvtw.Stream(sa[k].data)); B = wlpart.Partition(rvtw.Stream(sb[k].data))
            drop = sorted({int(i) for i in ((manifest.get('members_dropped') or {}).get(k) or ())})      # c2x-opusadds q78: a delete that emptied members and dropped them (Revit 2025 VM PASS q74j/q81j; an empty member is CorruptModel)
            if drop:      # realign the source to the output: the declared source members must be the only ones missing; frames are re-derived (checked by frame_model), so only their raw pairwise compare is skipped
                if not manifest.get('deleted') or drop[0] < 0 or drop[-1] >= len(A.mem) or len(A.mem) - len(B.mem) != len(drop):
                    bad.append(('dirty_members', '%s members_dropped %s does not match member count %d -> %d' % (k, drop[:8], len(A.mem), len(B.mem)))); continue
                A.mem = [m for i, m in enumerate(A.mem) if i not in set(drop)]
            if len(A.mem) != len(B.mem): bad.append(('dirty_members', '%s member count %d -> %d' % (k, len(A.mem), len(B.mem)))); continue
            diff = {i for i, (x, y) in enumerate(zip(A.mem, B.mem)) if x['raw'] != y['raw']}
            want = set(dm.get(k, ()))
            if diff - want: bad.append(('dirty_members', '%s members %s differ but are not declared (declared %s)' % (k, sorted(diff - want)[:8], sorted(want)[:8])))      # subset, not equality: the writer's dirty flag also covers members it only re-cut (wlpart sets dirty on every re-cut member)
            for i, (x, y) in enumerate(zip(A.mem, B.mem)):      # an UNDECLARED member is left untouched by the writer: its COMPRESSED bytes must equal the source's, not just decode equal (found: a 1-bit flip inside a deflate stream that still inflated to identical raw was accepted)
                if i in want or i in diff: continue
                if bytes(A.st.payload[x['pos']:x['end']]) != bytes(B.st.payload[y['pos']:y['end']]): bad.append(('dirty_members', '%s undeclared member %d: compressed bytes differ though raw is equal' % (k, i)))
            try: GA, GB = list(A.gaps), list(B.gaps)
            except AttributeError: GA = GB = None
            if GA is not None and drop:      # dropped members: frame bytes re-derived by the writer (frame_model checks them); keep the universal size rule and the count
                import struct as _st
                for j, (g, m) in enumerate(zip(GB, B.mem)):
                    if len(g) >= 6 and _st.unpack_from('<I', g, 2)[0] != m['end'] - m['pos'] + 8: bad.append(('dirty_members', '%s frame after member %d: size field is not member length + 8' % (k, j)))
                if len(GA) - len(drop) != len(GB): bad.append(('dirty_members', '%s frame count %d -> %d with %d member(s) dropped' % (k, len(GA), len(GB), len(drop))))
                GA = None
            if GA is not None:      # framing bytes (headers between members, partition header, tail): not part of any member or element, so nothing else sees a flip there (found by a probe: every flip in them was accepted)
                MASK = set(range(2, 6)) | set(range(12, 24))        # frame k: own size at +2, 'next' fields at +12/+16/+20 (the writer's rebuild() updates exactly these, for dirty members and their predecessor frame)
                for j, (u, v) in enumerate(zip(GA, GB)):
                    if bytes(u) == bytes(v): continue
                    ok = (j in want or (j + 1) in want) and len(u) == len(v) and all(t in MASK for t in range(len(u)) if u[t] != v[t])
                    if not ok: bad.append(('dirty_members', '%s frame after member %d differs outside the size fields of a declared neighbour' % (k, j)))
                import struct as _st
                for j, (g, m) in enumerate(zip(GB, B.mem)):      # universal in the sources probed (403 of 403, 1010 of 1010 frames): the frame after member j holds, at +2, the member's compressed length + 8
                    if len(g) >= 6 and _st.unpack_from('<I', g, 2)[0] != m['end'] - m['pos'] + 8: bad.append(('dirty_members', '%s frame after member %d: size field is not member length + 8' % (k, j)))
                if len(GA) != len(GB): bad.append(('dirty_members', '%s frame count %d -> %d' % (k, len(GA), len(GB))))
                if bytes(A.tail) != bytes(B.tail) and not want: bad.append(('dirty_members', '%s tail differs with no declared member' % k))
                if bytes(A.hdr) != bytes(B.hdr):
                    HM = set(range(14, 18)) | (set(range(24, 36)) if 0 in want else set())
                    if not want or len(A.hdr) != len(B.hdr) or any(t not in HM for t in range(len(A.hdr)) if A.hdr[t] != B.hdr[t]): bad.append(('dirty_members', '%s partition header differs outside its size fields' % k))
            if manifest.get('member_pure_cut'):      # opt-in (writer, ONE delete op): a changed declared member must be the source member with exactly one contiguous span removed and nothing else changed (c2x-rvtsave 2026-11-12: a single byte flipped inside the declared member of a delete output was accepted; measured on 2024 HVAC: 3 of 3 members are pure cuts of 22..238 bytes)
                for i in diff & want:
                    ra, rb = A.mem[i]['raw'], B.mem[i]['raw']
                    pre = 0; m_ = min(len(ra), len(rb))
                    while pre < m_ and ra[pre] == rb[pre]: pre += 1
                    suf = 0
                    while suf < m_ - pre and ra[len(ra) - 1 - suf] == rb[len(rb) - 1 - suf]: suf += 1
                    if not (len(rb) < len(ra) and pre + suf >= len(rb)): bad.append(('member_cut', '%s member %d is not the source member with one span removed (len %d -> %d, common prefix %d + suffix %d)' % (k, i, len(ra), len(rb), pre, suf)))
            dig = manifest.get('member_raw_sha256')      # opt-in (writer): sha256 of each declared member of its own output; the output member must be identical (a flip on a byte the writer itself changed passed member_diff_ranges)
            if dig:
                import hashlib
                for i in diff & want:
                    h_ = (dig.get(k) or {}).get(str(i))
                    if h_ is not None and hashlib.sha256(bytes(B.mem[i]['raw'])).hexdigest() != h_: bad.append(('member_digest', '%s member %d differs from the writer\'s own output' % (k, i)))
            rng = manifest.get('member_diff_ranges')      # opt-in (writer): the exact byte runs it changed per equal-length declared member; any other differing byte is refused (c2x-rvtsave 2026-11-12: one-byte flip 31 B before the edit, inside the span window, was accepted)
            if rng:
                for i in diff & want:
                    ra, rb = A.mem[i]['raw'], B.mem[i]['raw']
                    ent = (rng.get(k) or {}).get(str(i))
                    if ent is None or len(ra) != len(rb): continue
                    ok = [False] * 0; j = 0; n = len(ra); rs = sorted(ent); q = 0
                    while j < n:
                        if ra[j] != rb[j]:
                            while q < len(rs) and rs[q][1] <= j: q += 1
                            if q >= len(rs) or not (rs[q][0] <= j < rs[q][1]): bad.append(('member_ranges', '%s member %d differs at byte %d outside the writer\'s declared runs' % (k, i, j))); break
                        j += 1
            span = manifest.get('member_span_max')      # opt-in (writer, single same-length edit): the bytes of a member that differ must lie in ONE window of at most this many bytes; closes most of 'a flip inside a declared member' (measured: move/rotate windows <= 531 B in 70-130 KB members)
            if span:
                _ds = sorted(diff & want)      # a length change that crosses the 128 KB member cap moves bytes into the NEXT member: judge a run of adjacent changed members as one concatenated block (c5x-fam2020: Model value >= 40 chars)
                _skip = set(); _chain = {}
                for i in _ds:
                    if i in _skip: continue
                    j = i      # a longer string can cascade the 128 KB re-cut through SEVERAL adjacent members (measured 85-87 on a 2024 template): judge the run of adjacent changed members as one block when any member of the run changed length
                    while j + 1 in diff and j + 1 in want and j + 1 < len(A.mem) and j + 1 < len(B.mem): j += 1
                    if not any(len(A.mem[t]['raw']) != len(B.mem[t]['raw']) for t in range(i, j + 1)): j = i
                    if j > i: _chain[i] = tuple(range(i, j + 1)); _skip.update(range(i + 1, j + 1))
                for i in _ds:
                    if i in _skip: continue
                    if i in _chain: ra = b''.join(bytes(A.mem[t]['raw']) for t in _chain[i]); rb = b''.join(bytes(B.mem[t]['raw']) for t in _chain[i])
                    else: ra, rb = A.mem[i]['raw'], B.mem[i]['raw']
                    if len(ra) >= 1 << 22 or len(rb) >= 1 << 22: continue
                    if i not in _chain and len(ra) != len(rb) and (manifest.get('member_raw_sha256') or {}).get(k, {}).get(str(i)) == __import__('hashlib').sha256(bytes(rb)).hexdigest(): continue      # a string growth re-lays one member out (header cksum/len + offset fixups over tens of KB, measured 31 KB on a 2026 Site member): the member is pinned byte-exactly to the writer's own output by member_raw_sha256, so the single-window rule adds nothing; a flip changes the hash and is refused by member_digest
                    pre = 0; m_ = min(len(ra), len(rb))
                    while pre < m_ and ra[pre] == rb[pre]: pre += 1
                    suf = 0
                    while suf < m_ - pre and ra[len(ra) - 1 - suf] == rb[len(rb) - 1 - suf]: suf += 1
                    win = max(len(ra), len(rb)) - pre - suf      # equal lengths: first to last differing byte; a length change (string edit): the span between the common prefix and the common suffix
                    if ra != rb and win > span and len(ra) == len(rb) and manifest.get('member_diff_bytes_max'):      # same-length edit that also patches copies of the value elsewhere in the member: bound the DIFFERING BYTES and runs instead of the window (f31: ~110 B in 8 runs over 5.8 KB)
                        nb_ = sum(1 for t in range(pre, len(ra) - suf) if ra[t] != rb[t]); nr_ = sum(1 for t in range(pre, len(ra) - suf) if ra[t] != rb[t] and (t == pre or ra[t - 1] == rb[t - 1]))
                        if nb_ <= manifest['member_diff_bytes_max'] and nr_ <= manifest.get('member_diff_runs_max', 16): continue
                    if ra != rb and win > span: bad.append(('member_span', '%s member %d differs over %d bytes (max %d)' % (k, i, win, span)))
        return bad

    def expand(self, manifest):
        return set(manifest.get('modified', ())), set(manifest.get('added', ())), set(manifest.get('deleted', ()))

    def side_effects(self, manifest):
        """With an element-level view, an element edit rewrites the partition / global streams that hold it; those stream keys
        are tolerated only when something is declared and the element keys (strict) cover the content. Identity stays byte-strict."""
        if not self.elements_fn or not any(manifest.get(k) for k in ('modified', 'added', 'deleted')): return set()
        return {k for k in getattr(self, '_keys', ()) if k.startswith(('stream:Partitions/', 'stream:Global/'))}

    def _frame_model(self, bufs):
        """c9x-codexfeed 2026-11-27: every changed Partitions stream must not gain a frame whose piece code / X1 / X2 disagrees with the payload-derived
        model (write-lab framegen.derive, same rules as rvt-ballet save._frame_check; X1 of a last piece tolerated, VM-proven). Set-based: a frame index
        that already mismatched in the source with the same values is tolerated, any other mismatch is refused (a count rule would let a save swap one
        mismatch for another). Before this, savegate alone accepted a wrong piece code next to a re-written member (only rvt-ballet's own pre-check
        caught it); Revit rejects wrong piece codes (CArchiveException 105, PATTERNS cases13) and stale X1/X2 (e25c 2025, cp 2024). Fails closed."""
        out = []
        try:
            import cfb as _c, rvtw as _w, wlpart as _wl, framegen as _fg, zlib as _z, struct
            A, B = (_c.CFB(bytes(x)).streams() for x in bufs)
            def _width(S):
                P = _w.Stream(S['Global/ElemTable'].data).payload; i = P.find(_w.GZ)
                et = _z.decompressobj(-15).decompress(P[i + 10:]); n = struct.unpack_from('<I', et, 2)[0]
                return _w.elemtable_id_width(et)      # c3x-opusjudge 262: 2024+ families carry a 600-byte ElemTable trailer (was W=4 there: false refusal + blind frame model)
            W = _width(B)
            def _mm(data):
                _st = _w.Stream(data); pt = _wl.Partition(_st, 12 + W)
                if pt.n <= 3: return set()
                exp = _fg.derive([m['raw'] for m in pt.mem], [len(g) for g in pt.gaps], W); r = set(); _P = bytes(_st.payload)
                for k, v in exp.items():
                    if k >= 0 and len(pt.gaps[k]) != 32: continue
                    u = struct.unpack_from('<8I', _P, 12) if k < 0 else struct.unpack('<8I', bytes(pt.gaps[k])); got = (u[2], u[3], u[5], u[6]); m = tuple(v[:4])      # k = -1: the frame in front of member 0 = partition head bytes 12..44 (its X1/X2 were checked by nothing; model 0 mismatches on 73 Autodesk head frames 2020-2026)
                    if got != m and not (m[0] == 5 and got[0] == 5 and got[2:] == m[2:]): r.add((k, got, m))      # f6 (stamp = 101 + chain terminators before the member) added 2026-11-27: Revit 2024 VM rejects a wrong f6 on a code-4 frame (CorruptModelException, 2/2) and tolerates it on a code-6 frame; checked on every frame, 0 mismatches on 40 Autodesk originals 2020-2026
                return r
            for n, e in B.items():
                if not n.startswith('Partitions/') or (n in A and bytes(A[n].data) == bytes(e.data)): continue
                mo = _mm(bytes(e.data))
                if not mo: continue
                new = sorted(mo - (_mm(bytes(A[n].data)) if n in A else set()))
                if new: out.append(('frame_model', '%s: %d member frame(s) disagree with the payload (frame, file code/X1/X2/f6, model): %s' % (n, len(new), new[:3])))
        except Exception as ex:
            out.append(('frame_model', 'frame model could not run (%s: %s); refusing' % (type(ex).__name__, str(ex)[:80])))
        return out

    def validate(self, buf):
        import cfb, struct
        try:
            c = cfb.CFB(buf)
            s = c.streams()
        except VerifyFailed: raise
        except (AssertionError, IndexError, KeyError, struct.error, ValueError) as e:     # c1x-rvtread: a truncated/corrupt container used to surface as a bare AssertionError with no message
            raise VerifyFailed('output is not a readable compound file (corrupt or truncated): %s' % (str(e) or type(e).__name__))
        for need in ('BasicFileInfo', 'Formats/Latest', 'Global/Latest', 'Global/ElemTable', 'Global/PartitionTable', 'Global/History', 'Global/DocumentIncrementTable', 'Global/ContentDocuments', 'Contents', 'TransmissionData'):      # c1x-rvtread: same list as source_damage; a renamed/vanished core stream (directory name flip) used to pass validate ('ok 14 streams') for every stream but BasicFileInfo
            if need not in s: raise VerifyFailed('stream %s missing in output' % need)
            if len(s[need].data) < 64: raise VerifyFailed('core stream %s holds only %d bytes in the output (emptied or cut; smallest genuine core stream is 82 bytes)' % (need, len(s[need].data)))
        if len(buf) != (c.nsectors + 1) * c.ss + (512 - c.ss if c.major == 3 else 0) and len(buf) % c.ss:
            raise VerifyFailed('container length is not sector aligned')
        _t = _cfb_tail(bytes(buf))      # c2x-crossplat: a writer output with whole unused sectors after the last used one (a short/long write) is not a file the writer meant to produce; 534 of 534 clean writer outputs checked have none
        if _t: raise VerifyFailed('output: ' + _t)
        import struct
        try:      # c4x-rvtgap 2026-12-06 (t_flip seed 3 ESCAPE): a flipped byte in the slack after the end of a regular stream's last sector was ACCEPTED. The writer zero-fills that slack in every output (2024 + 2026 family, no edit and edit), so any nonzero slack byte in an output is damage.
            _hdr = c.ss if c.ss == 4096 else 512
            for _n, _e in s.items():
                if _e.size < 4096: continue
                _ch = []; _x = _e.start
                while _x < 0xFFFFFFF0 and len(_ch) <= len(c.fat): _ch.append(_x); _x = c.fat[_x]
                if not _ch: continue
                _end = _hdr + _ch[-1] * c.ss; _used = _e.size - (len(_ch) - 1) * c.ss
                if 0 < _used < c.ss and any(buf[_end + _used:_end + c.ss]): raise VerifyFailed('stream %s: nonzero bytes in the slack after its last byte (the writer zero-fills it)' % _n)
            _mfs = []      # same for the MINI stream: slack of each small stream's last 64-byte mini sector, and miniFAT entries past the mini stream's end (the writer fills them with 0 or FREESECT; t_flip seed 5 ESCAPES: a flip in Global/History slack and in miniFAT entry 810 were ACCEPTED)
            _x = struct.unpack('<I', c.header[60:64])[0]
            while _x < 0xFFFFFFF0 and len(_mfs) <= len(c.fat) * (c.ss // 4): _mfs += struct.unpack_from('<%dI' % (c.ss // 4), buf, _hdr + _x * c.ss); _x = c.fat[_x]
            _root = c.entries[0]; _rch = []; _x = _root.start
            while _x < 0xFFFFFFF0 and len(_rch) <= len(c.fat): _rch.append(_x); _x = c.fat[_x]
            if _root.size % 64 or _root.size > len(_rch) * c.ss or _root.size < (len(_rch) - 1) * c.ss: raise VerifyFailed('root entry size %d does not match its mini-stream chain of %d sector(s) (t_flip seed 83: a flipped high byte of the root size was ACCEPTED; 1042 of 1042 genuine local files satisfy size %% 64 == 0 and (chain-1)*ss <= size <= chain*ss)' % (_root.size, len(_rch)))
            if _mfs and _rch:
                _mini = lambda m: _hdr + _rch[(m * 64) // c.ss] * c.ss + (m * 64) % c.ss
                _nm = -(-_root.size // 64)
                for _i in range(_nm, len(_mfs)):
                    if _mfs[_i] not in (0, 0xFFFFFFFF): raise VerifyFailed('miniFAT entry %d lies past the end of the mini stream but is neither 0 nor free (%#x)' % (_i, _mfs[_i]))
                for _n, _e in s.items():
                    if _e.size >= 4096 or _e.size == 0: continue
                    _mc = []; _x = _e.start
                    while _x < 0xFFFFFFF0 and len(_mc) <= len(_mfs): _mc.append(_x); _x = _mfs[_x] if _x < len(_mfs) else 0xFFFFFFFE
                    _u = _e.size - (len(_mc) - 1) * 64
                    if _mc and 0 < _u < 64 and _mc[-1] < _nm:
                        _o = _mini(_mc[-1])
                        if any(buf[_o + _u:_o + 64]): raise VerifyFailed('stream %s: nonzero bytes in the mini-sector slack after its last byte (the writer zero-fills it)' % _n)
        except VerifyFailed: raise
        except Exception: pass
        nfat = struct.unpack('<I', c.header[44:48])[0]       # c4x-rvtwrite2: Revit 2024 VM rejects ('docfile has been corrupted') a flipped byte in an UNUSED header DIFAT entry
        for i in range(min(nfat, 109), 109):
            if struct.unpack('<I', c.header[76 + 4 * i:80 + 4 * i])[0] != 0xFFFFFFFF: raise VerifyFailed('header DIFAT entry %d is not free although only %d FAT sectors are used' % (i, nfat))
        n_fs = sum(1 for v in c.fat if v == 0xFFFFFFFD)       # c2x-crossplat: Revit 2024 VM rejects ('docfile has been corrupted') a flipped header FAT sector count (bytes 44-47); the FAT itself marks its own sectors
        if n_fs != nfat: raise VerifyFailed('header FAT sector count %d but the FAT marks %d FAT sectors' % (nfat, n_fs))
        if struct.unpack('<I', c.header[56:60])[0] != 4096: raise VerifyFailed('header mini stream cutoff is %d, not 4096' % struct.unpack('<I', c.header[56:60])[0])   # c2x-crossplat: Revit 2024 VM rejects a flipped cutoff (bit 0 of byte 56); 156 of 156 local files have 4096
        ms, nmf, seen = struct.unpack('<I', c.header[60:64])[0], 0, set()       # c2x-crossplat: Revit 2024 VM rejects a flipped miniFAT sector count (bit 0 of byte 64)
        while ms < 0xFFFFFFFA and ms not in seen and ms < len(c.fat): seen.add(ms); nmf += 1; ms = c.fat[ms]
        if struct.unpack('<I', c.header[64:68])[0] != nmf: raise VerifyFailed('header miniFAT sector count %d but the miniFAT chain has %d sectors' % (struct.unpack('<I', c.header[64:68])[0], nmf))
        if c.major == 4:                       # c1x-rvtsave: Revit 2024 VM rejects ('docfile has been corrupted') a v4 header whose directory sector count (0x28) is not the directory chain length; the 6 other dead header fields (CLSID, minor version, reserved, tx signature, empty DIFAT start) open fine
            ds, n_dir, seen = struct.unpack('<I', c.header[48:52])[0], 0, set()
            while ds < 0xFFFFFFFA and ds not in seen and ds < len(c.fat): seen.add(ds); n_dir += 1; ds = c.fat[ds]
            if struct.unpack('<I', c.header[40:44])[0] != n_dir: raise VerifyFailed('header directory sector count %d but the directory chain has %d sectors' % (struct.unpack('<I', c.header[40:44])[0], n_dir))
        for n, e in s.items():                 # c4x-rvtwrite2: a file cut at a sector boundary parses; its streams are then shorter than declared
            if len(e.data) != e.size: raise VerifyFailed('stream %s holds %d bytes but declares %d (file truncated?)' % (n, len(e.data), e.size))
        try:
            import rvtw, wlpart
            ym = re.search(r'(20[12]\d)', s['BasicFileInfo'].data.decode('utf-16le', 'ignore'))
            lim = RVT_MEMBER_MAX_BY_YEAR.get(ym.group(1), RVT_MEMBER_MAX) if ym else RVT_MEMBER_MAX
            for n, e in s.items():
                if not n.startswith('Partitions/'): continue
                st = rvtw.Stream(e.data)
                if len(st.payload) < 40: continue
                for k, m in enumerate(wlpart.Partition(st).mem):
                    if len(m['raw']) > lim:       # every real 2024/2026 file tops out at exactly 131088 (12 files); Revit rejects larger members (vcheck rule)
                        raise VerifyFailed('%s member %d holds %d bytes, above the %d Revit limit' % (n, k, len(m['raw']), lim))
        except VerifyFailed: raise
        except Exception as ex: raise VerifyFailed('partition framing of the output could not be checked: %s %s' % (type(ex).__name__, ex))
        _dm = self.source_damage(buf)      # c1x-rvtread item 146: every check that refuses a damaged SOURCE must also refuse an OUTPUT (half-cut core streams passed validate 10/10 though source_damage flags all 10)
        if _dm: raise VerifyFailed('output is damaged (%d problem(s), first: %s)' % (len(_dm), _dm[0]))
        return 'ok %d streams' % len(s)


def pick_adapter(buf, adapter=None):
    if adapter is not None:
        return adapter, adapter.sniff(buf) or '?'
    for cls in (DwgAdapter, RvtAdapter):
        a = cls(); v = a.sniff(buf)
        if v: return a, v
    raise UnsupportedVersion('unknown or unsupported file format (not a writable DWG/RVT)')


def partition_tail_ok(da, db):
    """bytes after the last gzip member of a changed partition (stream data da -> db) must be the source tail followed only by zeros, EXCEPT the own-size field
    (bytes 2..6) of the trailing frame when the writer rewrote the LAST member: there the source must already hold (its last member length + 8) and the output
    (the new last member length + 8). c5x-opusyears 2026-11-22: a real 2022 move in the last member of Partitions/2 was refused although only offset 2 differed."""
    import struct, rvtw as _w, wlpart as _wl
    pa, pb = _wl.Partition(_w.Stream(da)), _wl.Partition(_w.Stream(db)); ta, tb = bytes(pa.tail), bytes(pb.tail)
    if ta.rstrip(b'\0') == tb.rstrip(b'\0'): return True
    if len(ta) < 6 or len(tb) < 6 or not pa.mem or not pb.mem: return False
    la, lb = pa.mem[-1]['end'] - pa.mem[-1]['pos'], pb.mem[-1]['end'] - pb.mem[-1]['pos']
    return (ta[:2] == tb[:2] and struct.unpack_from('<I', ta, 2)[0] == la + 8 and struct.unpack_from('<I', tb, 2)[0] == lb + 8
            and ta[6:].rstrip(b'\0') == tb[6:].rstrip(b'\0'))
