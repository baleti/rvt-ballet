import sys,json,collections
from sch import schema
def norm(cl):
    names=[c['name'] for c in cl]
    def nm(i): i=(i&0x7fff)-12; return names[i] if 0<=i<len(names) else "#%d"%i
    out={}
    for c in cl:
        fs=[]
        for f in c['fields']:
            g={k:v for k,v in f.items() if k not in('ref','ref2','T')}
            if 'ref' in f: g['ref']=nm(f['ref'])
            if 'ref2' in f: g['ref2']=nm(f['ref2'])
            fs.append(g)
        d={'parent':nm(c['parent']) if not c['parent']&0x8000 else 'def:'+c.get('parent_def',''),'X':c['X'],'Y':c['Y'],'M':c.get('M'),'fields':fs,'guids':c['guids']}
        out.setdefault(c['name'],d)
    return out
if __name__=='__main__':
    a=norm(schema(sys.argv[1])[0]); b=norm(schema(sys.argv[2])[0])
    print('names',len(a),len(b),'onlyA',sorted(set(a)-set(b)),'\nonlyB',len(set(b)-set(a)))
    ch=collections.Counter(); rows=[]
    for n in a:
        if n not in b: continue
        if a[n]==b[n]: ch['same']+=1; continue
        ks=tuple(k for k in a[n] if a[n][k]!=b[n][k]); ch[ks]+=1
        fa=[f['name'] for f in a[n]['fields']]; fb=[f['name'] for f in b[n]['fields']]
        rows.append({'cls':n,'keys':ks,'del':[x for x in fa if x not in fb],'add':[x for x in fb if x not in fa],'A':a[n],'B':b[n]})
    print(ch.most_common())
    json.dump(rows,open(sys.argv[3],'w'))
