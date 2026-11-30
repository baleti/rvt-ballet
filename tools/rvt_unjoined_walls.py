"""c1x-rvtdel 180: list SWalls that none of the join/sketch/boundary classes of the delete gate name (candidates the wall-delete gate can accept).  usage: rvt_unjoined_walls.py FILE [MAX]"""
import sys, os, re, collections
for p in (os.path.expanduser('~/rvt-research'), os.path.expanduser('~/rvt-research/write-lab'), os.path.dirname(os.path.dirname(os.path.abspath(__file__))) + '/tools'): sys.path.insert(0, p)
import rvt_xcache
f = sys.argv[1]; mx = int(sys.argv[2]) if len(sys.argv) > 2 else 20
recs = rvt_xcache.get_x(f)['recs']; pat = re.compile(r'EID\((\d+)\)')
walls = [int(k[0]) for k in recs if k[1] == 'SWall']; named = collections.defaultdict(set)
for k, r in recs.items():
    if k[1] in ('SWall', 'ArcWall', 'Floor', 'VarSketch', 'CurveElem', 'BaseRailing', 'LinearDimString', 'SketchPlane'):
        for m in pat.findall(str(r.get('fields'))): named[int(m)].add(int(k[0]))
free = [w for w in walls if not (named[w] - {w})]
print(len(walls), 'walls,', len(free), 'unnamed by the gate classes:', free[:mx])
