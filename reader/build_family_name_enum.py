import sys,glob,os,collections,json,re; sys.path.insert(0,os.path.expanduser('~/rvt-research'))
import rvt_xcache
FIELD={'DBViewType':'m_systemFamilyIdx','ConceptualConstructionType':'m_massSurfaceSubCategoryId','DimensionStyle':'m_dimensionStyleType'}
tab={c:collections.defaultdict(set) for c in FIELD}; seen=collections.Counter()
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
        if c in FIELD and e in gt and FIELD[c] in r['fields']:
            v=r['fields'][FIELD[c]]
            m=re.search(r'\((\d+)\)',str(v)); v=int(m.group(1))-(1<<64) if m and int(m.group(1))>=1<<63 else (int(m.group(1)) if m else v)
            tab[c][v].add(gt[e]); seen[c]+=1
    print(b[:34],dict(seen),flush=True)
out={c:{str(k):sorted(v) for k,v in d.items()} for c,d in tab.items()}
json.dump(out,open(os.path.expanduser('~/c7x-pout/fm.json'),'w'),indent=1)
print({c:{k:v for k,v in d.items() if len(v)>1} for c,d in out.items()})
