"""mutants_struct.py SRC EDITED: structural ElemTable mutants of an edited file; each must be refused by selfcheck.check. Prints aggregate."""
import sys,os,struct,tempfile
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0,'~/rvt-research/write-lab'); sys.path.insert(0,'~/rvt-research')
import cfb,rvtw,selfcheck
src,ed=sys.argv[1],sys.argv[2]; td=tempfile.mkdtemp(); p=os.path.join(td,'m.rvt')
def mutate(fn):
    ct=cfb.CFB(open(ed,'rb').read()); s=rvtw.Stream(ct.streams()['Global/ElemTable'].data); P=s.payload; st0=P.find(rvtw.GZ); raw,end=rvtw.read_member(P,st0)
    raw=bytearray(raw); n=struct.unpack_from('<I',raw,2)[0]; raw=fn(raw,n)
    try: mem=rvtw.gz_member(bytes(raw),P[st0:st0+10],None)
    except Exception: mem=rvtw.gz_member(bytes(raw),P[st0:st0+10],(end-8)-(st0+10))
    ct.streams()['Global/ElemTable'].data=s.build(P[:st0]+mem+P[end:],keep_spare=False); cfb.write(ct,p)
def dup(raw,n): raw[6+40*5:6+40*5+8]=raw[6+40*4:6+40*4+8]; return raw
def drop(raw,n): struct.pack_into('<I',raw,2,n-1); del raw[6+40*7:6+40*8]; return raw
def bogus(raw,n): struct.pack_into('<Q',raw,6+40*9,0x7fffff00); return raw
def swapcount(raw,n): struct.pack_into('<I',raw,2,n+1); raw[6+40*n:6+40*n]=bytes(40); return raw
res={}
for name,fn in (('dup_id',dup),('drop_row',drop),('bogus_id',bogus),('empty_row',swapcount)):
    try: mutate(fn); pr=selfcheck.check(src,p,0,0)      # strict: the edit was a move, nothing added or deleted
    except Exception as ex: pr=['exc %r'%ex]
    res[name]='refused' if pr else 'ACCEPTED'; print(name,res[name],'|',(pr[0][:90] if pr else ''),flush=True)
os.remove(p); os.rmdir(td)
print('STRUCT',sum(v=='refused' for v in res.values()),'/',len(res))
