"""Prototype (c2x-rvtmatrix item 88): decode the source once, fork per edit attempt (Mark set_string over the first 30 FamilyInstances) so refused attempts cost ~1 s instead of ~10 s; prints per-attempt time and the sha256 of the accepted output. usage: tools/rvt_fork_edit_proto.py FILE.rvt  (no repo code is changed; Linux only)"""
import os,sys,time,hashlib
sys.path.insert(0,'~/src/rvt-ballet')
for p in ('~/rvt-research','~/rvt-research/write-lab','~/src/savegate','~/rvt-research/edit-lab'): sys.path.insert(0,os.path.expanduser(p))
os.environ['RVTBALLET_EDIT_BACKEND']='rvtedit'
import rvt_geometry as G, rvtedit
from rvtballet import edit
F=os.path.expanduser(sys.argv[1]); buf=open(F,"rb").read()
ix=G.file_geometry_index(F); ids=[e for e,v in ix.items() if str(v)=='FamilyInstance'][:30]
t=time.time(); pre=rvtedit.Edit(F); print('decode once',round(time.time()-t,1),flush=True)
calls=[0]; orig=rvtedit.Edit
def fake(a): calls[0]+=1; return pre
rvtedit.Edit=fake
T0=time.time()
for e in ids:
    r,w=os.pipe(); t=time.time(); pid=os.fork()
    if pid==0:
        os.close(r); calls[0]=0
        try: out=edit.apply_full(buf,[edit.validate_op({'op':'set_string','eid':e,'param':'Mark','value':'p88'})])[0]; msg='ACCEPTED %s calls=%d'%(hashlib.sha256(out).hexdigest()[:12],calls[0])
        except edit.EditError as ex: msg='refused calls=%d'%calls[0]
        except BaseException as ex: msg='ERR %s %s'%(type(ex).__name__,str(ex)[:60])
        os.write(w,msg.encode()); os._exit(0)
    os.close(w); os.waitpid(pid,0); print(round(time.time()-t,1),os.read(r,200).decode(),flush=True)
    if 'ACCEPTED' in open('/dev/null').read() : pass
    if True and 'ACCEPTED' in globals().get('last',''): break
print('total attempts',round(time.time()-T0,1))
