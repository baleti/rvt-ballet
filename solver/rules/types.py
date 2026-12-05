"""Types lane rules (c7x-opussolvertypes): change_type, duplicate type, type parameters, symbol regeneration, year upgrade."""
from . import Rule, register

register(Rule('CT-SET', 'types', 'change_type', ['instance.m_masterSymbolId', 'instance.m_pInstanceInfo.m_symbolId (non-derived)'], 1,
              'PROPOSED', note='primary: both symbol ids point at the new type when the instance has no derived symbol'))
register(Rule('CT-DERIVED-SET', 'types', 'change_type',
              ['role:instance (cellList surfaces, stable face refs, B-rep history, GeomTable)',
               'role:target symbol if inactive (activation: m_active 0->1, generated geometry, refFaces, outline)',
               'role:mutual header-deletion partners (geometry joins: B-rep edge history)',
               'role:IndependentTag whose m_taggedId is the instance (m_headLocation)',
               'role:new derived symbol when the instance has one (ADD), host of a hosted instance'], 3,
              'PROPOSED', evidence=['evidence/types.jsonl#ct24_671837'],
              note='the SET of elements Revit rewrites is predicted from the graph; their contents come from a Revit twin (level 3) until formulas exist'))
def tag_head(outline_minmax, rel_head):
    """IndependentTag head = centre of the tagged element's header Outline.m_minmax + m_relHeadLocation (rel z is 0)."""
    lo, hi = outline_minmax[:3], outline_minmax[3:]
    return [(a + b) / 2 + r for a, b, r in zip(lo, hi, rel_head)]


register(Rule('CT-TAG-HEAD', 'types', 'change_type', ['IndependentTag.m_oTagOrientationCell.m_headLocation'], 1, 'PROPOSED',
              formula=tag_head, evidence=['evidence/types.jsonl#taghead_671837'],
              note='scope: m_tagRelOffsetCondition == 1 only (HVAC 2024 28/28 exact; condition 2 on duct curves 0/121 = other anchor, refuse). Needs a 2nd year'))

register(Rule('TP-DERIVED-SET', 'types', 'type_edit',
              ['role:edited type', 'role:elements that die with the type (instances, derived symbols) and their dependents', 'role:hosts'], 3,
              'PROPOSED', note='contents from a Revit twin (level 3) until per-class formulas exist; no witness yet'))
