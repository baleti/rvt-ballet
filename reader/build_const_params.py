"""Build const_params.json: per Revit year, per element class, parameters that every element of that class lists with ONE value
in the Revit exports (gt4/*.tsv). Usage: build_const_params.py OUT.json [exclude-substring]"""
import glob, json, sys, collections, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rvt_xcache
CORPUS = '/srv/tank/remote-host-archive/2026-11-01/rvtfix/corpus'
out, excl = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else None)
n = collections.defaultdict(collections.Counter)                       # (year,class) -> elements
v = collections.defaultdict(collections.Counter)                       # (year,class,name,storage) -> {value: count}
for f in sorted(glob.glob('gt4/*.tsv')):
    if excl and excl in f: continue
    base = f.split('/')[-1]; yr = base[:4]; cur = None
    cp = '%s/%s/%s' % (CORPUS, yr, base[5:-4])
    rc = {}                                                            # element id -> READER class (the key rvt_params applies); Revit's own class names differ (SWall, AngularDim, ...)
    if os.path.exists(cp):
        for (e, c), r in rvt_xcache.get_x_ro(cp)['recs'].items(): rc.setdefault(e, c)
    for l in open(f, errors='replace'):
        p = l.rstrip('\n').split('\t')
        if p[0] == 'E':
            cur = rc.get(int(p[1])) if p[1].isdigit() else None
            if cur: n[yr][cur] += 1
        elif p[0] == 'P' and cur and len(p) > 5 and cur is not None: v[(yr, cur, p[3], p[4])][p[5]] += 1
tab = {}
for (yr, c, nm, st), cnt in v.items():
    tot = sum(cnt.values()); top, tc = cnt.most_common(1)[0]
    if n[yr][c] < 20 or tot < 0.98 * n[yr][c] or tc < 0.995 * tot or st not in ('Integer', 'Double', 'ElementId', 'String'): continue
    try: val = {'Integer': int, 'ElementId': int, 'Double': float, 'String': str}[st](top)
    except ValueError: continue
    tab.setdefault(yr, {}).setdefault(c, []).append([nm, st, val])
json.dump(tab, open(out, 'w'), indent=0)
print({y: sum(len(x) for x in d.values()) for y, d in tab.items()})
