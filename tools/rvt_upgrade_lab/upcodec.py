"""upcodec: lossless schema-driven decode/encode of Revit serialized objects (c3x-opusupgrade 2026-11-28).
Decoder = rvt_decode.Dec (the reference grammar) with three lossless changes: strings keep invalid UTF-16 (surrogatepass), the two
4-byte null slot spellings (0 and 0xffffffff) are kept apart, and every pointer slot keeps its handle. Encoder = exact mirror.
Round-trip rule: encode(decode(body)) == body is checked per object by the caller; anything that does not round-trip is refused."""
import os, sys, struct, re
sys.path.insert(0, os.path.expanduser('~/rvt-research')); os.environ.setdefault('RVT_GEOM', '1')
import rvt_decode as D

class Null:
    __slots__ = ('raw',)
    def __init__(s, raw): s.raw = raw
    def __eq__(s, o): return isinstance(o, Null) and o.raw == s.raw
    def __hash__(s): return hash(s.raw)
    def __repr__(s): return 'Null(%#x)' % s.raw
class RawStr(bytes): pass

class LDec(D.Dec):
    def prim(s, b, p, kind):
        if kind == 8:
            n = struct.unpack_from('<I', b, p)[0]
            if n > D.STRCAP or p + 4 + 2 * n > len(b): raise D.Desync('string length %d at %d' % (n, p))
            raw = bytes(b[p + 4:p + 4 + 2 * n])
            try: v = raw.decode('utf-16le', 'surrogatepass')
            except UnicodeDecodeError: v = RawStr(raw)
            return v, p + 4 + 2 * n
        return D.Dec.prim(s, b, p, kind)
    def slot(s, b, p, stars, pend, path):
        v = struct.unpack_from('<I', b, p)[0]
        if v == 0: return Null(0), p + 4
        if v != 0xffffffff:
            if (s.backref and v in s.defined) or stars == 3: return {'ref': v}, p + 4
            s.defined.add(v)
        tag = struct.unpack_from('<H', b, p + 4)[0]
        if v == 0xffffffff and not (12 <= tag < 12 + len(s.s.c)): return Null(0xffffffff), p + 4
        if not 12 <= tag < 12 + len(s.s.c): raise D.Desync('pointer tag %d at %d' % (tag, p))
        slot = {'handle': v, 'ptr': tag, 'cls': s.s.c[tag - 12]['name']}; pend.append((slot, tag)); return slot, p + 6
    def es_slot(s, b, p, pend, path):
        v = struct.unpack_from('<I', b, p)[0]
        if v == 0: return Null(0), p + 4
        g = b[p + 4:p + 20].hex(); slot = {'handle': v, 'es': g}; pend.append((slot, ('ES', g))); return slot, p + 20

def _key(out, cname, fname):
    return fname if fname not in out else cname + '::' + fname

def _ldec_struct(s, b, p, ci, pend, path, top_out=None):
    if not 0 <= ci < len(s.s.c): raise D.Desync('bad class index %d' % ci)
    if s._gg != '0' or s._m or s.hints: raise D.Desync('upcodec: decoder experiments/hints active')
    out = {} if top_out is None else top_out
    for k in s.s.chain(ci):
        cn = s.s.c[k]['name']
        for f in s.s.c[k]['fields']:
            key = _key(out, cn, f['name'])
            if cn == 'ESEntity' and f['name'] == 'm_blob': out[key], p = s.es_slot(b, p, pend, path); continue
            out[key], p = s.value(b, p, f, pend, path + [cn, f['name']])
    if s.s.c[ci]['name'] == 'ElementId' and len(out) == 1:
        (v,) = out.values()
        if isinstance(v, dict) and len(v) == 1: v = next(iter(v.values()))
        return D.EID(v) if isinstance(v, int) else v, p
    return out, p
LDec.struct = _ldec_struct

def decode_obj(dec, b, off, defined=(1, 2)):
    """one top-level object (class tag at off). -> (tree, end) ; raises on incomplete decode"""
    tag = struct.unpack_from('<H', b, off)[0]
    dec.err = None; dec.maxh = 2; dec.defined = set(defined); dec.visited = []
    v, q, c = dec.body(b, off + 2, tag, [dec.s.name(tag)], top=True)
    if not c: raise D.Desync('incomplete: %s' % dec.err)
    return {'cls': dec.s.c[tag - 12]['name'], 'v': v}, q

class Enc:
    """encoder for one schema (class list as from fmt_parser); W = id width"""
    def __init__(s, classes, W=4, es_schemas=None):
        s.sch = D.Schema(classes); s.c = classes; s.W = W; s.es = es_schemas or {}
        s.tag = {c['name']: i + 12 for i, c in enumerate(classes)}
    def chain(s, ci): return s.sch.chain(ci)
    # ---- primitives
    def prim(s, out, kind, v):
        if kind == 9: out += bytes.fromhex(v); return
        if kind == 8:
            raw = bytes(v) if isinstance(v, RawStr) else v.encode('utf-16le', 'surrogatepass')
            out += struct.pack('<I', len(raw) // 2) + raw; return
        fmt, sz = D.PRIM[kind]; out += struct.pack(fmt, v)
    def value(s, out, f, v, pend, lvl=0):
        types = f['types']; ns = f.get('ns') or [None] * len(types)
        T = types[lvl]; kind = T & 0xff; fl = (T >> 8) & 0xff; n = ns[lvl] if lvl < len(ns) else None
        last = lvl == len(types) - 1
        ref = f.get('ref') if (lvl == 0 or last) and 'ref' in f else f.get('ref2')
        if kind == 0x0d:
            if not (fl & 0x10 and not fl & 0x40): out += struct.pack('<I', len(v))
            elif len(v) != n: raise ValueError('fixed array length')
            for x in v: s.value(out, f, x, pend, lvl + 1)
            return
        if fl & 0x10 and not fl & 0x40:
            if len(v) != n: raise ValueError('fixed elem array length')
            for x in v: s.elem(out, kind, fl & ~0x10, ref, x, pend)
            return
        s.elem(out, kind, fl, ref, v, pend)
    def elem(s, out, kind, fl, ref, v, pend):
        if kind == 0x0e:
            if (fl & 0xf0) == 0x50 and (fl & 0x0f):
                if v is None: out += b'\xff\xff\xff\xff'; return
                out += struct.pack('<I', len(v))
                for x in v: s.slot(out, x, pend)
                return
            if fl in (1, 2, 3) or fl == 4: s.slot(out, v, pend); return
            ref = (ref or 0) & 0x7fff
            if fl == 0x50:
                if v is None: out += b'\xff\xff\xff\xff'; return
                out += struct.pack('<I', len(v))
                for x in v: s.struct(out, ref - 12, x, pend)
                return
            if fl == 0: s.struct(out, ref - 12, v, pend); return
            raise ValueError('flags %#x kind 0e' % fl)
        if fl in (0x50, 0x51):
            if kind in (1, 2): out += struct.pack('<I', len(v)) + v; return
            out += struct.pack('<I', len(v))
            for x in v: s.prim(out, kind, x)
            return
        s.prim(out, kind, v)
    def slot(s, out, v, pend):
        if isinstance(v, Null): out += struct.pack('<I', v.raw); return
        if 'ref' in v and 'handle' not in v: out += struct.pack('<I', v['ref']); return
        if 'es' in v: out += struct.pack('<I', v['handle']) + bytes.fromhex(v['es']); pend.append(v); return
        out += struct.pack('<IH', v['handle'], s.tag[v['cls']]); pend.append(v)
    def struct(s, out, ci, v, pend):
        nm = s.c[ci]['name']
        if nm == 'ElementId' and not isinstance(v, dict):
            fs = [f for k in s.chain(ci) for f in s.c[k]['fields']]
            if len(fs) != 1: raise ValueError('ElementId layout')
            f = fs[0]; T = f['types'][0]
            if (T & 0xff) == 0x0e and ((T >> 8) & 0xff) == 0:      # collapsed nested struct of one field
                ci2 = (f['ref'] & 0x7fff) - 12; f2 = [g for k in s.chain(ci2) for g in s.c[k]['fields']]
                v = {f['name']: {f2[0]['name']: int(v)}} if len(f2) == 1 else None
            else: v = {f['name']: int(v)}
        seen = set()
        for k in s.chain(ci):
            cn = s.c[k]['name']
            for f in s.c[k]['fields']:
                key = f['name'] if f['name'] not in seen else cn + '::' + f['name']; seen.add(key)
                if cn == 'ESEntity' and f['name'] == 'm_blob':
                    s.slot(out, v[key], pend); continue
                s.value(out, f, v[key], pend)
    ES_PRIM = D.Dec.ES_PRIM
    def es_value(s, out, tn, v):
        if tn in ('TCHAR', 'AString'): s.prim(out, 8, v); return
        if tn in s.ES_PRIM: out += struct.pack(s.ES_PRIM[tn][0], v); return
        if tn == 'GUIDvalue': out += bytes.fromhex(v); return
        if tn == 'ElementId': out += struct.pack('<I' if s.W == 4 else '<Q', int(v)); return
        if tn == 'XYZ': out += struct.pack('<3d', *v); return
        if tn == 'UV': out += struct.pack('<2d', *v); return
        if tn == 'ESEntity': s.slot(out, v, s._pend); return
        raise ValueError('ES type %s' % tn)
    def es_body(s, out, guid, v, pend):
        sc = s.es[guid]; s._pend = pend
        for f in sorted(sc['m_fields'], key=lambda f: f['m_entryIndex']):
            cont = f['m_containerType']; tn = f['m_fieldTypeName']; x = v[f['m_fieldName']]
            if cont == 0: s.es_value(out, tn, x)
            elif cont == 1:
                out += struct.pack('<I', len(x))
                for y in x: s.es_value(out, tn, y)
            elif cont == 2:
                m = re.match(r'std::pair<\s*(\w+)\s*,\s*(\w+)\s*>', tn); out += struct.pack('<I', len(x))
                for a, b2 in x: s.es_value(out, m.group(1), a); s.es_value(out, m.group(2), b2)
    def obj(s, o):
        """top-level object tree -> bytes (tag + fixed part + pointer bodies breadth-first)"""
        from collections import deque
        out = bytearray(struct.pack('<H', s.tag[o['cls']])); pend = []
        s.struct(out, s.tag[o['cls']] - 12, o['v'], pend)
        q = deque(pend)
        while q:
            sl = q.popleft(); npend = []
            if 'es' in sl: s.es_body(out, sl['es'], sl['obj'], npend)
            else: s.struct(out, s.tag[sl['cls']] - 12, sl['obj'], npend)
            q.extend(npend)
        return bytes(out)
