"""Change-set planner: intent -> ChangeSet(primary, derived, refusals). Never guesses: an unknown role is a refusal."""
from dataclasses import dataclass, field


@dataclass
class ChangeSet:
    intent: dict
    primary: list = field(default_factory=list)      # (eid, path, value)
    derived: dict = field(default_factory=dict)      # eid -> (role, rule id)
    added: list = field(default_factory=list)        # roles of elements Revit is predicted to create
    may_add_derived_of: set = field(default_factory=set)   # master symbol ids whose new derived symbols Revit may create
    may_remove: set = field(default_factory=set)     # element ids Revit may delete (old derived symbols)
    refusals: list = field(default_factory=list)
    def writable(self):
        return not self.refusals


def _hdr_deletion(ed, eid):
    import sys
    from rvtballet import edit as E
    return E._hdr_deletion_ids(ed, eid)


def plan_change_type(ed, eid, new_type):
    """ed: rvtedit.Edit of the original. Predicts the set of elements Revit's ChangeTypeId rewrites (rule CT-DERIVED-SET)."""
    cs = ChangeSet({'op': 'change_type', 'eid': eid, 'type': new_type})
    e = ed.g.e
    r = e.trace(eid)[2]; f = r.get('fields') or {}
    if r.get('class') != 'FamilyInstance': cs.refusals.append('element %d is %s, not a FamilyInstance' % (eid, r.get('class'))); return cs
    master = int(f.get('m_masterSymbolId')); sym = int((f.get('m_pInstanceInfo') or {}).get('obj', f.get('m_pInstanceInfo') or {}).get('m_symbolId', -1)) if isinstance(f.get('m_pInstanceInfo'), dict) else None
    cs.primary.append((eid, 'm_masterSymbolId', new_type))
    cs.derived[eid] = ('instance geometry', 'CT-DERIVED-SET')
    t = e.trace(new_type)[2]; tf = t.get('fields') or {}
    if t.get('class') != 'FamilySymbol': cs.refusals.append('target %d is not a FamilySymbol' % new_type); return cs
    if sym is not None and sym != master: cs.added.append('derived symbol of %d against the host' % new_type)
    cs.derived[new_type] = ('target symbol (activation if inactive; header in-use flag)', 'CT-DERIVED-SET')
    host = f.get('m_hostId'); host = int(host) if host is not None and int(host) < (1 << 62) else None
    mine = _hdr_deletion(ed, eid) or set()
    skip = ('FamilySymbol', 'Level', 'Phase', 'DesignOption', 'Workset', 'SketchPlane', 'View', 'ViewPlan', 'GStyleElem', 'Category')
    def partners(x):
        out = set(); m_ = _hdr_deletion(ed, x) or set()
        for y in sorted(m_ - {0, x}):
            try: c = e.trace(y)[2].get('class') or ''
            except Exception: continue
            if c in skip: continue
            t_ = _hdr_deletion(ed, y)
            if t_ is None or x in t_: out.add((y, c))
        # elements naming x in their header deletion list (hosted / joined to x)
        for y in ed.dependents(x):
            try: c = e.trace(y)[2].get('class') or ''
            except Exception: continue
            if c not in skip: out.add((y, c))
        return out
    for y, c in partners(eid):
        if y in (master, sym): continue
        if c == 'IndependentTag': cs.derived[y] = ('tag head', 'CT-TAG-HEAD')
        else: cs.derived.setdefault(y, ('joined/dependent %s' % c, 'CT-DERIVED-SET'))
    cs.may_add_derived_of.add(new_type)
    for y in list(cs.derived):      # ct24_608209: joined framing re-trimmed -> derived symbols replaced, masters touched
        try: fy = e.trace(y)[2]
        except Exception: continue
        if fy.get('class') != 'FamilyInstance': continue
        ff = fy.get('fields') or {}; my = int(ff.get('m_masterSymbolId', -1))
        ii = ff.get('m_pInstanceInfo') or {}; ii = ii.get('obj', ii) if isinstance(ii, dict) else {}
        sy = int(ii.get('m_symbolId', -1)) if ii else -1
        if y != eid and my > 0 and my < (1 << 62):
            cs.derived.setdefault(my, ('master type of a joined instance', 'CT-DERIVED-SET'))
        if sy > 0 and sy != my and sy < (1 << 62):
            cs.may_remove.add(sy); cs.may_add_derived_of.add(my)
    from .refindex import RefIndex      # v3 (ct24fac_593281): elements whose records reference the instance or its host (dimension / spot witness refs)
    R = getattr(ed, '_solver_refindex', None) or RefIndex(ed.g); ed._solver_refindex = R
    hosts = ([host] if host is not None else []) + [int(h) for k_ in ('m_extraHostIds', 'm_explicitHostIds') for h in (f.get(k_) or []) if int(h) < (1 << 62)]
    for h in hosts: cs.derived.setdefault(h, ('host', 'CT-DERIVED-SET'))
    for x in [eid] + hosts:
        for y in R.owners(x):
            if y in (master, sym, new_type): continue
            cs.derived.setdefault(y, ('references %d' % x, 'CT-DERIVED-SET'))
    if host is not None:
        cs.derived.setdefault(host, ('host', 'CT-DERIVED-SET'))
        for y, c in partners(host):
            if y != eid: cs.derived.setdefault(y, ('partner of host: %s' % c, 'CT-DERIVED-SET'))
    return cs


def plan_type_edit(ed, type_eid, limit=5000):
    """type parameter / material edit (rule TP-DERIVED-SET, level 3): candidates = the type, every element that dies with it
    (instances, derived symbols: header deletion lists name the type), their dependents (tags, derived symbols) and hosts.
    Above `limit` candidates: refuse (a lift that large is not reviewable)."""
    cs = ChangeSet({'op': 'type_edit', 'type': type_eid}); e = ed.g.e
    cs.derived[type_eid] = ('edited type', 'TP-DERIVED-SET')
    todo = [type_eid]; seen = {type_eid}
    while todo:
        x = todo.pop()
        for d in ed.dependents(x):
            if d in seen: continue
            seen.add(d)
            try: r = e.trace(d)[2]
            except Exception: cs.refusals.append('dependent %d undecodable' % d); continue
            cs.derived[d] = ('dependent %s of %d' % (r.get('class'), x), 'TP-DERIVED-SET'); todo.append(d)
            h = (r.get('fields') or {}).get('m_hostId')
            if h is not None and int(h) < (1 << 62) and int(h) not in cs.derived: cs.derived[int(h)] = ('host', 'TP-DERIVED-SET')
        if len(cs.derived) > limit: cs.refusals.append('more than %d candidate elements' % limit); break
    return cs


def plan(ed, intent):
    if intent.get('op') == 'change_type': return plan_change_type(ed, intent['eid'], intent['type'])
    if intent.get('op') in ('set_type_num', 'set_type_material', 'set_type_eid', 'set_type_yesno'): return plan_type_edit(ed, intent['eid'])
    cs = ChangeSet(intent); cs.refusals.append('no solver plan for op %r' % intent.get('op')); return cs
