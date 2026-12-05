"""Decoded element access. Wraps the research decoder (rvtedit) read-only."""
import os, sys
for _lib in ('~/rvt-research', '~/rvt-research/write-lab', '~/rvt-research/edit-lab'):
    _p = os.path.expanduser(_lib)
    if _p not in sys.path: sys.path.insert(0, _p)


class Elem:
    __slots__ = ('eid', 'cls', 'fields', 'part', 'off', 'complete')
    def __init__(self, eid, cls, fields, part, off, complete):
        self.eid, self.cls, self.fields, self.part, self.off, self.complete = eid, cls, fields, part, off, complete
    def flat(self):
        return flatten(self.fields)


class Model:
    def __init__(self, path):
        import rvtedit
        self.path = path
        self._ed = rvtedit.Edit(path)
        self._cache = {}

    def elem(self, eid):
        if eid not in self._cache:
            try:
                pn, off, r, _log, _q = self._ed.g.e.trace(eid)
            except Exception as ex:          # not present / not decodable
                self._cache[eid] = None
                return None
            self._cache[eid] = Elem(eid, r.get('class'), r.get('fields') or {}, pn, off, bool(r.get('complete')))
        return self._cache[eid]


def _norm(v):
    s = type(v).__name__
    if s == 'EID':
        return ('EID', int(v))
    if isinstance(v, float):
        return v
    return v


def flatten(obj, prefix='', out=None):
    """Nested dict/list tree -> {path: leaf}. Pointer wrappers {'handle','ptr','obj'} keep 'obj' and drop the
    serializer-local ptr/handle numbers (they renumber on every save: proven noise)."""
    if out is None: out = {}
    if isinstance(obj, dict):
        if 'obj' in obj and set(obj) <= {'handle', 'ptr', 'obj'}:
            return flatten(obj['obj'], prefix, out)
        if set(obj) == {'ref'}:
            out[prefix + '@ref'] = 'ref'; return out       # back-reference to an already-serialized pointer
        if not obj: out[prefix] = {}; return out
        for k, v in obj.items():
            flatten(v, prefix + ('.' if prefix else '') + str(k), out)
    elif isinstance(obj, (list, tuple)):
        if not obj: out[prefix] = []; return out
        out[prefix + '#len'] = len(obj)
        for i, v in enumerate(obj):
            flatten(v, '%s[%d]' % (prefix, i), out)
    else:
        out[prefix] = _norm(obj)
    return out
