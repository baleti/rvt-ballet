import sys,glob,os,collections,json,re; sys.path.insert(0,os.path.expanduser('~/rvt-research'))
import rvt_xcache
def norm(v):
    m=re.search(r'^EID\((\d+)\)$',str(v))
    if m: n=int(m.group(1)); return str(n-(1<<64) if n>=1<<63 else n)
    return str(v)
VAR={'FloorAttributes','SpotElevationStyle','BrowserOrganization','TilePatternType','StairsPathType','StairsRunType','StairsLandingType','StairsSupportType','StairsType','AbsDuctType','AbsFlexDuctType','RbsCableTrayType','RbsConduitType','ImageSymbol','RebarBendingDetailType','CustomElementType','MEPSystemZoneElementType','CompoundCeilingType'}
M=collections.defaultdict(lambda:collections.defaultdict(lambda:collections.defaultdict(set)))  # class->field->value->names
for t in sorted(glob.glob(os.path.expanduser('~/rvt-research/gt4new/*.tsv'))):
    b=os.path.basename(t)[:-8]; y=b[:4]; path=f'corpus/{y}/{b[5:]}.rvt'
    if not os.path.exists(path): continue
    gt={}
    for l in open(t):
        q=l.rstrip('\r\n').split('\t')
        if len(q)>5 and q[0]=='P' and q[3]=='Family Name': gt[int(q[1])]=q[5]
    try: x=rvt_xcache.get_x_ro(path)
    except Exception: continue
    for (e,c),r in x['recs'].items():
        if c in VAR and e in gt:
            for k,v in r['fields'].items():
                if isinstance(v,(int,str)) and not isinstance(v,bool) and 'm_id'!=k and len(str(v))<60: M[c][k][norm(v)].add(gt[e])
    print(b[:34],flush=True)
res={}
for c,fs in M.items():
    best=None
    for k,d in fs.items():
        names=set().union(*d.values())
        if len(names)>1 and all(len(v)==1 for v in d.values()):
            cand=(len(d),k)
            if best is None or cand<best[0]: best=(cand,k,{a:next(iter(b)) for a,b in d.items()})
    res[c]=None if best is None else {'field':best[1],'map':best[2]}
    print(c, None if best is None else (best[1],len(best[2])))
json.dump(res,open(os.path.expanduser('~/c7x-pout/fd.json'),'w'),indent=1)
