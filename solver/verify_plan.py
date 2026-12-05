"""Compare a recorded prediction (pred json from the planner) with a Revit twin dir. Verdict HIT only when every element Revit
changed is a candidate, every element Revit added is a derived FamilySymbol of an allowed master, and every removal is allowed.
usage: python3 -m solver.verify_plan PRED.json TWINDIR"""
import json, os, sys
from .model import Model


def verify(pred, twin):
    p = json.load(open(pred)); d = json.load(open(os.path.join(twin, 'BASE_AFTER.json')))
    cand = set(p['candidates']); tw = {c['id'] for c in d['changed']}
    out = {'changed': len(tw), 'outside': sorted(tw - cand), 'added': len(d['added']), 'removed': len(d['removed'])}
    ma = set(p.get('may_add_derived_of', [])); mr = set(p.get('may_remove', []))
    bad_add = []
    if d['added']:
        m = Model(os.path.join(twin, 'after.rvt'))
        for a in d['added']:
            x = m.elem(a); mid = int(x.fields.get('m_masterId', -1)) if x else -1
            if not (x and x.cls == 'FamilySymbol' and mid in ma): bad_add.append((a, x and x.cls, mid))
    out['bad_add'] = bad_add; out['bad_remove'] = sorted(set(d['removed']) - mr)
    out['verdict'] = 'HIT' if not (out['outside'] or bad_add or out['bad_remove']) else 'MISS'
    return out


if __name__ == '__main__':
    print(json.dumps(verify(sys.argv[1], sys.argv[2])))
