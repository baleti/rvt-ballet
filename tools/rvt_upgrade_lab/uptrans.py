"""uptrans: translate a decoded object tree from schema A (older year) to schema B (newer year) (c3x-opusupgrade 2026-11-28).
Fields are matched by (owning class, name), then by unique name in the chain. Types must be equal after index->name normalization,
else a rule is needed. Added fields take a value from RULES (migration from the old struct) or DEFAULTS (constants learned from
Revit's own upgrade twin); anything else raises Refuse."""
import collections
from upcodec import Null, RawStr
import rvt_decode as D

class Refuse(Exception): pass

def _nm(classes, i):
    i = (i & 0x7fff) - 12; return classes[i]['name'] if 0 <= i < len(classes) else '#%d' % i

def ftype_sig(classes, f):
    return (tuple(f['types']), tuple(f.get('ns') or ()), _nm(classes, f['ref']) if 'ref' in f else None, _nm(classes, f['ref2']) if 'ref2' in f else None)

class Schema2:
    def __init__(s, classes):
        s.c = classes; s.by = {c['name']: i for i, c in enumerate(classes)}; s.sch = D.Schema(classes)
        s._lay = {}
    def layout(s, cname):
        """[(key, owner, fname, field)] in encode order (same key rule as upcodec)"""
        L = s._lay.get(cname)
        if L is not None: return L
        ci = s.by[cname]; seen = set(); L = []
        for k in s.sch.chain(ci):
            cn = s.c[k]['name']
            for f in s.c[k]['fields']:
                key = f['name'] if f['name'] not in seen else cn + '::' + f['name']; seen.add(key); L.append((key, cn, f['name'], f))
        s._lay[cname] = L; return L

class Translator:
    def __init__(s, clsA, clsB, defaults=None, rules=None):
        s.A = Schema2(clsA); s.B = Schema2(clsB); s.defaults = defaults or {}; s.rules = rules or {}
        s.collect = False; s.stats = collections.Counter(); s.missing = collections.Counter(); s._plan = {}
    def plan(s, cname):
        p = s._plan.get(cname)
        if p is not None: return p
        if cname not in s.B.by: raise Refuse('class %s does not exist in the target schema' % cname)
        if cname not in s.A.by: raise Refuse('class %s not in source schema' % cname)
        LA = s.A.layout(cname); LB = s.B.layout(cname)
        byown = {(o, n): (k, f) for k, o, n, f in LA}; byname = collections.defaultdict(list)
        for k, o, n, f in LA: byname[n].append((k, f))
        used = set(); steps = []
        for kb, ob, nb, fb in LB:
            src = byown.get((ob, nb))
            if src is None and len(byname.get(nb, ())) == 1 and sum(1 for x in LB if x[2] == nb) == 1: src = byname[nb][0]
            if src is not None:
                ka, fa = src; used.add(ka)
                if ftype_sig(s.A.c, fa) == ftype_sig(s.B.c, fb): steps.append(('copy', kb, ka, fb))
                else: steps.append(('retype', kb, ka, fb, (ob, nb)))
            else: steps.append(('add', kb, None, fb, (ob, nb)))
        dropped = [(o, n) for k, o, n, f in LA if k not in used]
        p = s._plan[cname] = (steps, dropped, [x[0] for x in LA] == [x[0] for x in LB] and all(st[0] == 'copy' for st in steps))
        return p
    # ---- values
    def struct(s, v, cname):
        if cname == 'ElementId' and not isinstance(v, dict): return v
        steps, dropped, same = s.plan(cname)
        out = {}
        for st in steps:
            if st[0] == 'copy': out[st[1]] = s.value(v[st[2]], st[3])
            else:
                key = (cname, st[4][0], st[4][1]); r = s.rules.get(key) or s.rules.get(st[4])
                if r is not None: out[st[1]] = r(v, s); s.stats['rule:%s.%s' % st[4]] += 1; continue
                if st[0] == 'add' and key in s.defaults: out[st[1]] = s.defaults[key]; s.stats['default:%s.%s.%s' % key] += 1; continue
                s.missing[(st[0],) + key] += 1
                if s.collect: out[st[1]] = None; continue
                raise Refuse('%s field %s.%s of %s has no rule' % (st[0], st[4][0], st[4][1], cname))
        for d in dropped: s.stats['drop:%s.%s' % d] += 1
        return out
    def value(s, v, f, lvl=0):
        types = f['types']; ns = f.get('ns') or [None] * len(types)
        T = types[lvl]; kind = T & 0xff; fl = (T >> 8) & 0xff
        last = lvl == len(types) - 1
        ref = f.get('ref') if (lvl == 0 or last) and 'ref' in f else f.get('ref2')
        if kind == 0x0d: return [s.value(x, f, lvl + 1) for x in v]
        if fl & 0x10 and not fl & 0x40: return [s.elem(x, kind, fl & ~0x10, ref) for x in v]
        return s.elem(v, kind, fl, ref)
    def elem(s, v, kind, fl, ref):
        if kind != 0x0e: return v
        if (fl & 0xf0) == 0x50 and (fl & 0x0f): return None if v is None else [s.slot(x) for x in v]
        if fl in (1, 2, 3, 4): return s.slot(v)
        cn = _nm(s.B.c, ref or 0)
        if fl == 0x50: return None if v is None else [s.struct(x, cn) for x in v]
        if fl == 0: return s.struct(v, cn)
        raise Refuse('flags %#x' % fl)
    def slot(s, v):
        if isinstance(v, Null) or ('ref' in v and 'handle' not in v): return v
        if 'es' in v: return v
        o = dict(v); o['obj'] = s.struct(v['obj'], v['cls']); return o
    def obj(s, o):
        return {'cls': o['cls'], 'v': s.struct(o['v'], o['cls'])}

def walk_values(classes, o):
    """yield (class, owner, field, value) for every struct field in a decoded tree (schema of that tree)"""
    S = Schema2(classes); out = []
    def st(v, cname):
        if cname == 'ElementId' and not isinstance(v, dict): return
        for key, own, fn, f in S.layout(cname):
            x = v[key]; out.append((cname, own, fn, x)); val(x, f)
    def val(v, f, lvl=0):
        types = f['types']; T = types[lvl]; kind = T & 0xff; fl = (T >> 8) & 0xff; last = lvl == len(types) - 1
        ref = f.get('ref') if (lvl == 0 or last) and 'ref' in f else f.get('ref2')
        if kind == 0x0d:
            for x in v: val(x, f, lvl + 1)
            return
        if fl & 0x10 and not fl & 0x40:
            for x in v: el(x, kind, fl & ~0x10, ref)
            return
        el(v, kind, fl, ref)
    def el(v, kind, fl, ref):
        if kind != 0x0e or v is None: return
        if (fl & 0xf0) == 0x50 and (fl & 0x0f):
            for x in v: sl(x)
            return
        if fl in (1, 2, 3, 4): sl(v); return
        cn = _nm(classes, ref or 0)
        if fl == 0x50:
            for x in v: st(x, cn)
            return
        if fl == 0: st(v, cn)
    def sl(v):
        if isinstance(v, Null) or 'obj' not in v or 'es' in v: return
        st(v['obj'], v['cls'])
    st(o['v'], o['cls']); return out
