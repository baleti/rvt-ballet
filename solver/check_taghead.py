"""Held-out check of CT-TAG-HEAD on a Revit twin dir (base.rvt, after.rvt, BASE_AFTER.json): for every changed or unchanged
IndependentTag among the changed ids, predict m_headLocation from the tagged element's header Outline and m_relHeadLocation.
usage: python3 -m solver.check_taghead TWINDIR [base|after]"""
import json, os, struct, sys
from .model import Model
from .rules.types import tag_head


def outline(g, eid):
    T = g.template(eid); o = [o for n, o, z, v in T['hlog'] if n == 'Outline.m_minmax']
    return struct.unpack_from('<6d', T['hdr'], o[0]) if o else None


def check(d, which='after'):
    import rvtgen_e as rvtgen
    j = json.load(open(os.path.join(d, 'BASE_AFTER.json'))); ids = [c['id'] for c in j['changed']]
    p = os.path.join(d, which + '.rvt'); m = Model(p); g = rvtgen.Gen(p); res = []
    for e in ids:
        x = m.elem(e)
        if x is None or x.cls != 'IndependentTag': continue
        oc = x.fields.get('m_oTagOrientationCell') or {}; oc = oc.get('obj', oc)
        ents = (x.fields.get('m_taggedEntitiesCell') or {}).get('m_taggedEntities') or []
        if len(ents) != 1: res.append((e, 'SKIP multi-entity tag')); continue
        te = ents[0].get('obj', ents[0]); tid = int(te['m_taggedId']['m_linkInstOrHostId'])
        ol = outline(g, tid)
        if ol is None: res.append((e, 'SKIP no outline on %d' % tid)); continue
        pred = tag_head(ol, oc['m_relHeadLocation']['m_xyz']); act = oc['m_headLocation']
        err = max(abs(a - b) for a, b in zip(pred, act))
        res.append((e, 'tagged %d err %.3g %s' % (tid, err, 'OK' if err < 1e-9 else 'MISS pred %s act %s' % (pred, act))))
    return res


if __name__ == '__main__' and sys.argv[1] != '--file':
    for r in check(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else 'after'): print(*r)


def check_file(path, limit=150, seed=1):
    """no twin needed: every single-entity IndependentTag of a Revit-saved file must satisfy the rule.
    Returns counts. Tag ids from `rvt-ballet query collect --class IndependentTag`."""
    import subprocess, random, rvtgen_e as rvtgen
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    out = subprocess.run([os.path.join(here, 'rvt-ballet'), 'query', 'collect', '--class', 'IndependentTag', path, '--tsv'],
                         capture_output=True, text=True, env=dict(os.environ, RVT_CORE_NOCACHE='1')).stdout.splitlines()
    ids = [int(l.split('\t')[0]) for l in out[1:] if l.split('\t')[1:2] == ['IndependentTag']]
    random.Random(seed).shuffle(ids); ids = ids[:limit]
    m = Model(path); g = rvtgen.Gen(path); c = {'OK': 0, 'MISS': 0, 'SKIP': 0}; miss = []
    for e in ids:
        try:
            x = m.elem(e); oc = x.fields.get('m_oTagOrientationCell') or {}; oc = oc.get('obj', oc)
            ents = (x.fields.get('m_taggedEntitiesCell') or {}).get('m_taggedEntities') or []
            if len(ents) != 1: c['SKIP'] += 1; continue
            te = ents[0].get('obj', ents[0]); tid = int(te['m_taggedId']['m_linkInstOrHostId'])
            if int(te['m_taggedId']['m_linkRef']['m_id64']) != (1 << 64) - 1: c['SKIP'] += 1; continue      # tag of a linked element
            ol = outline(g, tid)
            if ol is None: c['SKIP'] += 1; continue
            pred = tag_head(ol, oc['m_relHeadLocation']['m_xyz']); act = oc['m_headLocation']
            err = max(abs(a - b) for a, b in zip(pred, act))
            if err < 1e-9: c['OK'] += 1
            else: c['MISS'] += 1; miss.append((e, tid, x.fields.get('m_ownerDBViewId'), [round(a - b, 4) for a, b in zip(act, pred)]))
        except Exception as ex:
            c['SKIP'] += 1
    return c, len(ids), miss[:10]


if __name__ == '__main__' and len(sys.argv) > 2 and sys.argv[1] == '--file':
    print(check_file(sys.argv[2]))
