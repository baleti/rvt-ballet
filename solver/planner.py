"""Change-set planner: intent -> ChangeSet(primary, derived, refusals). Never guesses: an unknown role is a refusal."""
from dataclasses import dataclass, field


@dataclass
class ChangeSet:
    intent: dict
    primary: list = field(default_factory=list)      # (eid, path, value)
    derived: dict = field(default_factory=dict)      # eid -> (role, rule id)
    added: list = field(default_factory=list)        # roles of elements Revit is predicted to create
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
    if host is not None:
        cs.derived.setdefault(host, ('host', 'CT-DERIVED-SET'))
        for y, c in partners(host):
            if y != eid: cs.derived.setdefault(y, ('partner of host: %s' % c, 'CT-DERIVED-SET'))
    return cs


def plan(ed, intent):
    if intent.get('op') == 'change_type': return plan_change_type(ed, intent['eid'], intent['type'])
    cs = ChangeSet(intent); cs.refusals.append('no solver plan for op %r' % intent.get('op')); return cs
