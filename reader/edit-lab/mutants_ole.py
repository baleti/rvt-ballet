"""mutants_ole.py SRC EDITED: container-level mutants of an edited file (truncation, magic, FAT/dir sector damage, gzip trailer zeroing); each must be refused by selfcheck.check (or fail to parse). Prints aggregate."""
import sys,os,struct,tempfile,random
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0,'~/rvt-research/write-lab'); sys.path.insert(0,'~/rvt-research')
import cfb,rvtw,selfcheck
src,ed=sys.argv[1],sys.argv[2]; td=tempfile.mkdtemp(); p=os.path.join(td,'m.rvt'); D=open(ed,'rb').read(); R=random.Random(7)
def sec(i): return 512*(i+1)
muts={}
for k,f in (('trunc_half',.5),('trunc_90',.9),('trunc_99',.99)): muts[k]=D[:int(len(D)*f)]
muts['trunc_1sector']=D[:-512]
muts['magic']=b'\x00'*8+D[8:]
b=bytearray(D); b[0x30:0x34]=b'\xff\xff\xff\x7f'; muts['dir_start_oob']=bytes(b)       # first directory sector out of range
b=bytearray(D); b[0x4c:0x50]=struct.pack('<I',0x7fffff); muts['difat0_bogus']=bytes(b)       # first FAT sector pointer
b=bytearray(D); b[0x28:0x2c]=struct.pack('<I',0xffff); muts['fatcount']=bytes(b)
ds=struct.unpack_from('<I',D,0x30)[0]; b=bytearray(D); b[sec(ds):sec(ds)+512]=bytes(512); muts['dir_sector_zero']=bytes(b)
b=bytearray(D); e=sec(ds); b[e+128:e+256]=D[e:e+128]; muts['dir_entry_dup']=bytes(b)       # entry 1 overwritten by entry 0
fs=struct.unpack_from('<I',D,0x4c)[0]; b=bytearray(D); b[sec(fs)+8:sec(fs)+16]=bytes(8); muts['fat_zero_chain']=bytes(b)
# gzip trailer zeroing of the largest partition's last member: find by scanning for the member in the file bytes
ct=cfb.CFB(D); st=ct.streams(); big=max((n for n in st if n.startswith('Partitions/')),key=lambda n:len(st[n].data))
d=st[big].data; i=d.rfind(rvtw.GZ); ct2=cfb.CFB(D); s2=ct2.streams()[big]; _S=rvtw.Stream(bytes(s2.data)); _P=bytearray(_S.payload); _ms=list(rvtw.members(bytes(_P),bytes(_P).find(rvtw.GZ))); _end=_ms[-1][1]; _P[_end-8:_end]=bytes(8); bb=_S.build(bytes(_P),keep_spare=False); s2.data=bytes(bb); q=os.path.join(td,'t.rvt'); cfb.write(ct2,q); muts['gz_trailer_zero']=open(q,'rb').read(); os.remove(q)
ct3=cfb.CFB(D); s3=ct3.streams()[big]; bb=bytearray(s3.data); mid=len(bb)//2; bb[mid:mid+64]=bytes(R.randrange(256) for _ in range(64)); s3.data=bytes(bb); cfb.write(ct3,q); muts['partition_mid_random']=open(q,'rb').read(); os.remove(q)
res={}
for name,data in muts.items():
    open(p,'wb').write(data)
    try: pr=selfcheck.check(src,p,None,None)
    except Exception as ex: pr=['exc %s'%type(ex).__name__]
    res[name]='refused' if pr else 'ACCEPTED'; print(name,res[name],'|',(str(pr[0])[:80] if pr else ''),flush=True)
os.remove(p); os.rmdir(td)
print('OLE',sum(v=='refused' for v in res.values()),'/',len(res))
