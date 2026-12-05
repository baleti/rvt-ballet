"""Rule registry. Each lane module registers its rules in REGISTRY (see ../README.md)."""
from dataclasses import dataclass, field


@dataclass
class Rule:
    id: str
    lane: str
    edit_class: str
    derives: list                 # field-path / element-role patterns this rule accounts for
    level: int                    # 1 formula, 2 regen emulation, 3 Revit-in-the-loop lift, 4 learned table
    status: str = 'PROPOSED'      # PROPOSED | PROVEN | FAILED | REFUSE
    formula: object = None        # callable or None
    evidence: list = field(default_factory=list)   # 'evidence/<file>.jsonl#<key>' strings
    note: str = ''


REGISTRY = {}


def register(rule):
    if rule.id in REGISTRY and REGISTRY[rule.id].lane != rule.lane:
        raise ValueError('rule id %s already registered by lane %s' % (rule.id, REGISTRY[rule.id].lane))
    REGISTRY[rule.id] = rule
    return rule
