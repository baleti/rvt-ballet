import sys,os; sys.path.insert(0,'~/rvt-research/write-lab')
import wledit
e=wledit.Editor(sys.argv[1]); part=sys.argv[2]; ids=sorted(e.m.ids)[::-1]; out=[]
for i in ids[:int(sys.argv[3])]:
    try: pn,o,r,log,q=e.trace(i)
    except Exception: continue
    if pn!=part or r['class']!='FamilyInstance': continue
    n={l[1] for l in log}
    if 'FamilyInstance.m_instOrigin' in n and not any(l[1]=='FamilyInstance.m_pCurveDriver' and l[4] not in (None,'None') for l in log): out.append(i)
    if len(out)>=3: break
print('PICK',part,out)
