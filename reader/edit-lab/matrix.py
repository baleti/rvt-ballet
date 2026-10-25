"""matrix.py YEAR FILE [FILE...] : per corpus file copy+move one FamilyInstance (+ string-free), oracle readback with audit; appends a row to matrix.tsv
usage: python3 matrix.py 2024 corpus/2024/42_...rvt ..."""
import sys,os,subprocess,re,json
HERE=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,HERE); sys.path.insert(0,'~/rvt-research/write-lab')
import wledit,oracle
year=int(sys.argv[1])
def pick(path):
    e=wledit.Editor(path); m=e.m; ids=sorted(m.ids)[::-1]; found=[]
    import struct
    ppn=None
    for i in ids[:int(os.environ.get('PICKMAX','500'))]:
        try:
            pn,o,r,log,q=e.trace(i)
        except Exception: continue
        if r['class']!='FamilyInstance' or (found and pn!=ppn) or (os.environ.get('PICKPART') and pn!=os.environ['PICKPART']): continue      # both elements in one partition (Gen edits one partition per save)
        n={l[1] for l in log}
        if any(l[1]=='FamilyInstance.m_pCurveDriver' and l[4] not in (None,'None') for l in log): continue      # curve-driven families (LocationCurve) are not supported by move/copy
        if 'FamilyInstance.m_instOrigin' in n and 'Trf.m_or' in n:
            v=[l[4] for l in log if l[1]=='FamilyInstance.m_instOrigin'][0]
            found.append(i); ppn=pn
            if len(found)==2: return found+[pn]
    return found
for f in sys.argv[2:]:
    f=os.path.abspath(f); base=os.path.basename(f); tag='mx_'+base[:2]
    row={'file':base,'year':year}
    try:
        a,b,part=pick(f); row['ids']=(a,b); row['part']=part
        dst=HERE+'/work/%s.rvt'%tag
        mid=HERE+'/work/%s_mid.rvt'%tag
        r=subprocess.run(['python3',HERE+'/rvtedit.py',f,mid,'cp:%d:7:0'%a],capture_output=True,text=True,timeout=1500,env=dict(os.environ,YEAR=str(year)))      # insert: last partition (CLI default)
        newid=int(re.search(r'copy (\d+)',r.stdout).group(1))
        r2=subprocess.run(['python3',HERE+'/rvtedit.py',mid,dst,'mv:%d:4:2'%b],capture_output=True,text=True,timeout=1500,env=dict(os.environ,YEAR=str(year),PART=part))   # existing element: its own partition
        r=r2
        row['new']=newid
        body='''foreach (var id in new long[]{%d,%d,%d}) { var e = E(id); if (e == null) { Console.WriteLine("RB "+id+" MISSING"); continue; } var lp = e.Location as LocationPoint; var bb = e.get_BoundingBox(null);
 Console.WriteLine("RB "+id+" loc="+(lp==null?"":lp.Point.X.ToString("R")+","+lp.Point.Y.ToString("R"))+" bbox="+(bb==null?"NULL":bb.Min.X.ToString("R")+","+bb.Min.Y.ToString("R"))); }'''%(a,b,newid)
        orig=oracle.run(year,f,tag+'o',body); new=oracle.run(year,dst,tag+'n',body,audit=True)
        open(HERE+'/work/%s_orig.txt'%tag,'w').write(orig); open(HERE+'/work/%s_new.txt'%tag,'w').write(new)
        def parse(t): return {int(m.group(1)):(m.group(2)) for m in re.finditer(r'RB (\d+) (.*)',t)}
        po,pn=parse(orig),parse(new)
        def xy(s):
            m=re.search(r'loc=([-\d.eE]+),([-\d.eE]+)',s); return (float(m.group(1)),float(m.group(2))) if m else None
        oa,ob=xy(po[a]),xy(po[b]); na,nb_,nn=xy(pn[a]),xy(pn[b]),xy(pn.get(newid,''))
        ok=all(abs(x-y)<1e-6 for x,y in ((na[0],oa[0]),(na[1],oa[1]),(nb_[0],ob[0]+4),(nb_[1],ob[1]+2),(nn[0],oa[0]+7),(nn[1],oa[1])))
        row['pass']=ok and 'RESULT ok' in new; row['bboxnull']='NULL' in pn.get(newid,'')
    except Exception as ex: row['error']=repr(ex)[:200]
    print(json.dumps(row),flush=True); open(HERE+'/matrix.tsv','a').write(json.dumps(row)+'\n')
