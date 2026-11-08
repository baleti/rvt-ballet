"""integrity check: every FamilyInstance.m_subInstTable child EID must exist as an element. usage: dangling.py FILE"""
import sys,os,re
for l in ('~/rvt-research','~/rvt-research/write-lab','~/rvt-research/edit-lab','~/src/savegate'): sys.path.insert(0,os.path.expanduser(l))
from savegate import rvt_elements as R
import rvtedit
src=sys.argv[1]; raw=open(src,'rb').read()
d=R.elements(raw); ed=rvtedit.Edit(src); n=bad=0
for e,v in d.items():
    if not v.startswith('FamilyInstance|'): continue
    m={l[1]:l[4] for l in ed.g.e.trace(e)[3]}
    for c in re.findall(r"first'?\W+EID\((\d+)\)",str(m.get('FamilyInstance.m_subInstTable'))):
        n+=1; c=int(c)
        if c not in d: bad+=1; print('DANGLING parent',e,'child',c,flush=True)
print('entries',n,'dangling',bad,'done',flush=True)
