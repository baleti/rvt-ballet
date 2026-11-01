import sys,os,struct
sys.path.insert(0,os.path.expanduser('~/rvt-research/write-lab')); sys.path.insert(0,os.path.expanduser('~/rvt-research'))
import wledit,cfb,wlrec
f=sys.argv[1]; ed0=wledit.Editor(f)
import rvt_geometry as G
ids=list(G.file_geometry_index(f))
cand=[]
for e in ids[:3000]:
    try:
        log=ed0.trace(e)[3]
    except Exception: continue
    s=[l for l in log if l[1] in ('ParamValueAString.m_value','DatumPlane.m_text','DBView.m_viewName','SymbolInfo.m_name')]
    if s: cand.append((e,s[0][1]))
    if len(cand)>=3: break
print('cands',cand)
src=cfb.CFB(open(f,'rb').read()); S={e.name:e.data for e in src.entries if e.type==2}
for eid,fld in cand:
  for L in (1,50,3000,70000):
    ed=wledit.Editor(f); txt=('Abü中'*L)[:L]
    try: r=ed.set_string(eid,fld,txt)
    except Exception as ex: print(eid,L,'REFUSED-EDIT',str(ex)[:80]); continue
    out=os.path.expanduser('~/c3x-tmp/rvt14/o.rvt'); ed.save(out)
    c=cfb.CFB(open(out,'rb').read()); D={e.name:e.data for e in c.entries if e.type==2}
    chg=[k for k in S if S[k]!=D.get(k)]; miss=set(S)^set(D)
    m=wlrec.Model(out); ed2=wledit.Editor(out); log=ed2.trace(eid)[3]
    back=[l for l in log if l[1]==fld]
    print(eid,fld,L,'changed streams',chg,'miss',miss,'delta',r['delta'],'size',os.path.getsize(f),'->',os.path.getsize(out),'reload ok',bool(back),'EXACT',(lambda b:(b[3]-b[2]-4)==2*L and txt.startswith(b[4]))(back[0]))
