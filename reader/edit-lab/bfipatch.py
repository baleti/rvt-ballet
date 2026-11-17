"""c9x-rvtadd: after DITADD, make BasicFileInfo agree with the new History episode entry (Revit's save does this too):
 old episode GUID string -> new GUID string (every occurrence), the u32 increment counter before the first GUID +1, the decimal counter strings after it (':  <n>' and the two '<n>' after the GUIDs) +1.
usage: bfipatch.py FILE (in place on a COPY you own; reads the new/old GUID from Global/History)"""
import sys,struct,re,uuid
sys.path.insert(0,'~/rvt-research/write-lab')
import cfb,rvtw
def patch(path):
    c=cfb.CFB(open(path,'rb').read()); S=c.streams()
    s=rvtw.Stream(S['Global/History'].data); P=s.payload; h=rvtw.read_member(P,P.find(rvtw.GZ))[0]
    ep=struct.unpack_from('<I',h,14)[0]; q=h.find(struct.pack('<I',ep),18)
    new=h[q+4:q+20]; assert h[q+20]==0x28; old=h[q+21:q+37]
    ns=str(uuid.UUID(bytes_le=new)); os_=str(uuid.UUID(bytes_le=old))
    d=bytearray(S['BasicFileInfo'].data); u=lambda t:t.encode('utf-16le')
    if d.count(u(os_))<2: raise ValueError('old episode GUID not in BasicFileInfo (%d)'%d.count(u(os_)))
    i=bytes(d).find(u(os_)); ctr=struct.unpack_from('<I',d,i-8)[0]; assert struct.unpack_from('<I',d,i-4)[0]==36
    struct.pack_into('<I',d,i-8,ctr+1)
    b=bytes(d).replace(u(os_),u(ns)); 
    for pre in (u(ns)+b'\x02\x00\x00\x00', u('00000000-0000-0000-0000-000000000000')+b'\x02\x00\x00\x00'):
        b=b.replace(pre+u(str(ctr)),pre+u(str(ctr+1)))
    b=b.replace(u(': '+str(ctr)+'\r\n'),u(': '+str(ctr+1)+'\r\n'))
    S['BasicFileInfo'].data=b
    k=bytearray(S['Contents'].data); k[87]=(k[87]+1)&255
    import zlib
    gi=bytes(k).find(b'\x1f\x8b\x08'); assert gi>=0
    pl=bytearray(zlib.decompressobj(31).decompress(bytes(k[gi:])))      # plaintext carries a copy of the DocumentIncrementTable counter (last u32 = first tail counter)
    struct.pack_into('<I',pl,len(pl)-4,struct.unpack_from('<I',pl,len(pl)-4)[0]+1)
    co=zlib.compressobj(9,zlib.DEFLATED,-15); raw=co.compress(bytes(pl))+co.flush()
    S['Contents'].data=bytes(k[:gi])+bytes(k[gi:gi+10])+raw+struct.pack('<II',zlib.crc32(bytes(pl))&0xffffffff,len(pl))
    cfb.write(c,path+'.part'); import os; os.replace(path+'.part',path)
    return ctr,ns
if __name__=='__main__': print(patch(sys.argv[1]))
