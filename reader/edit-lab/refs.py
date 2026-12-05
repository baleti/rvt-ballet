import sys,struct; sys.path.insert(0,'~/rvt-research/write-lab')
import rvtgen
g=rvtgen.Gen(sys.argv[1]); tid=int(sys.argv[2]); T=g.template(tid)
print(T['cls'],len(T['rec']),len(T['hdr']),len(T['item']))
for key,lk in (('rec','log'),('hdr','hlog')):
    for n,o,e,v in T[lk]:
        if e-o==8 and ('ElementId' in n or 'Id' in n or 'Elem' in n) and 'EID' not in n:
            val=struct.unpack_from('<Q',T[key],o)[0]
            if val not in (0xffffffffffffffff,) and val<10**7: print(key,n,o,val)
