"""patchrow.py SRC DST ID a b c : set the three increment fields of the ElemTable row of ID (light: no model decode)"""
import sys,struct,zlib; sys.path.insert(0,'~/rvt-research/write-lab')
import cfb,rvtw,adiff
src,dst,eid,a,b,c=sys.argv[1],sys.argv[2],int(sys.argv[3]),*map(lambda x:int(x,0),sys.argv[4:7])
ct=cfb.CFB(open(src,'rb').read()); name='Global/ElemTable'
s=rvtw.Stream(ct.streams()[name].data); P=s.payload; st0=P.find(rvtw.GZ); raw,end=rvtw.read_member(P,st0)
n=struct.unpack_from('<I',raw,2)[0]; raw=bytearray(raw); done=0
for k in range(n):
    o=6+40*k
    if struct.unpack_from('<Q',raw,o)[0]==eid: struct.pack_into('<3I',raw,o+8,a,b,c); done+=1
assert done==1,done
tgt=(end-8)-(st0+10)
try: mem=rvtw.gz_member(bytes(raw),P[st0:st0+10],tgt)
except ValueError: mem=rvtw.gz_member(bytes(raw),P[st0:st0+10],None)
new=P[:st0]+mem+P[end:]
ct.streams()[name].data=s.build(new,keep_spare=False)
cfb.write(ct,dst); print('patched',eid)
