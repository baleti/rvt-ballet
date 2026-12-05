import glob,collections,json,os,sys
files=sorted(glob.glob(os.path.expanduser('~/rvt-research/gt4new/*.tsv')))
excl=sys.argv[1] if len(sys.argv)>1 else None
cls_vals=collections.defaultdict(lambda:collections.defaultdict(set))   # class -> file -> values
def load(f):
    cl={};fn={}
    for l in open(f):
        q=l.rstrip('\r\n').split('\t')
        if q[0]=='E' and len(q)>3: cl[int(q[1])]=q[2]
        if len(q)>5 and q[0]=='P' and q[3]=='Family Name': fn[int(q[1])]=q[5]
    return cl,fn
data={f:load(f) for f in files}
def learn(excl):
    cv=collections.defaultdict(lambda:collections.defaultdict(set))
    for f,(cl,fn) in data.items():
        if excl and excl in f: continue
        for e,v in fn.items():
            if e in cl: cv[cl[e]][f].add(v)
    tab={}
    for c,d in cv.items():
        vals=set().union(*d.values())
        if len(vals)==1 and len(d)>=2: tab[c]=next(iter(vals))
    return tab
if excl:
    tab=learn(excl); f=[x for x in files if excl in x][0]; cl,fn=data[f]
    C=collections.Counter()
    for e,v in fn.items():
        c=cl.get(e)
        if c in tab: C['hit' if tab[c]==v else 'WRONG']+=1
        else: C['unknown']+=1
    print(excl,dict(C),len(tab))
if excl:
    import sys as _s; _s.path.insert(0,os.path.expanduser('~/rvt-research'))
    import rvt_params as RP
    y,b=os.path.basename(f)[:4],os.path.basename(f)[5:-8]
    p=RP.params(f'corpus/{y}/{b}.rvt'); C=collections.Counter()
    for e,v in fn.items():
        r=p.get(e)
        if r and not any(k.split('|')[0]=='Family Name' for k in r['params']):
            c=cl.get(e); C['hit' if tab.get(c)==v else ('WRONG' if c in tab else 'unknown')]+=1
    print('MISSING-ONLY',dict(C))
