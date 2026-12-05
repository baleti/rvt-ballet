"""solver.rules: shared rule registry (owner: lane core, c3x-opussolvercore). Lanes register rules from solver/rules/<lane>.py.

Rule fields (README 'Shared interface'): id, lane, edit_class, derives (field-path / stream patterns), formula (callable or None),
level 1..4 (1 witness-fit formula, 2 regeneration emulation, 3 Revit-in-the-loop lift, 4 learned table), status PROPOSED|PROVEN|FAILED|REFUSE,
evidence (list of dicts as in solver/evidence/*.jsonl). PROVEN needs >= 2 bases and >= 2 Revit years and one held-out witness predicted
before looking (check_proven enforces the counting part; held-out is a flag on the evidence row).
"""
import importlib, json, os, pkgutil
from dataclasses import dataclass, field
from typing import Callable, Optional

STATUSES = ('PROPOSED', 'PROVEN', 'FAILED', 'REFUSE')
EVIDENCE_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'evidence')


@dataclass
class Rule:
    id: str
    lane: str
    edit_class: str
    derives: list
    formula: Optional[Callable] = None
    level: int = 1
    status: str = 'PROPOSED'
    evidence: list = field(default_factory=list)
    doc: str = ''

    def proven_counts(self):
        ok = [e for e in self.evidence if e.get('result') == 'MATCH']
        return {'bases': len({e.get('base') for e in ok}), 'years': len({e.get('year') for e in ok}),
                'held_out': sum(1 for e in ok if e.get('held_out')), 'fail': sum(1 for e in self.evidence if e.get('result') == 'MISMATCH')}

    def check_proven(self):
        c = self.proven_counts()
        return c['bases'] >= 2 and c['years'] >= 2 and c['held_out'] >= 1 and c['fail'] == 0


REGISTRY = {}


def register(rule):
    if rule.id in REGISTRY and REGISTRY[rule.id].lane != rule.lane:
        raise ValueError('rule id %s already registered by lane %s' % (rule.id, REGISTRY[rule.id].lane))
    assert rule.status in STATUSES and 1 <= rule.level <= 4
    REGISTRY[rule.id] = rule
    return rule


def load_evidence():
    """attach solver/evidence/*.jsonl rows to their rules (row key 'rule')"""
    if not os.path.isdir(EVIDENCE_DIR): return
    for f in sorted(os.listdir(EVIDENCE_DIR)):
        if not f.endswith('.jsonl'): continue
        for line in open(os.path.join(EVIDENCE_DIR, f)):
            try: row = json.loads(line)
            except ValueError: continue
            r = REGISTRY.get(row.get('rule'))
            if r is not None: r.evidence.append(row)


def load_all():
    """import every lane module solver/rules/*.py (each calls register) and attach evidence"""
    here = os.path.dirname(os.path.abspath(__file__))
    for m in pkgutil.iter_modules([here]):
        importlib.import_module('%s.%s' % (__name__, m.name))
    load_evidence()
    return REGISTRY


def record(row, lane):
    """append one evidence row to solver/evidence/<lane>.jsonl"""
    os.makedirs(EVIDENCE_DIR, exist_ok=True)
    with open(os.path.join(EVIDENCE_DIR, '%s.jsonl' % lane), 'a') as f: f.write(json.dumps(row, sort_keys=True, default=str) + '\n')
