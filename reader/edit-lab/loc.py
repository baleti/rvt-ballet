import sys,struct; sys.path.insert(0,'~/rvt-research/write-lab')
import rvtgen
g=rvtgen.Gen(sys.argv[1]); W=g.W
sd=g.e.m.sch.by['SerializedDummy']+12; print('dummy tag',sd,hex(sd))
for tid in map(int,sys.argv[2:]):
    L=g.locate(tid); print(tid,L['hdr'],L['rec'])
    for s,l in L['zone']:
        k=s+4; print('  zone',s,l,'tag',hex(struct.unpack_from('<H',g.bj,k+W+8)[0]),'L',struct.unpack_from('<I',g.bj,k+W+4)[0])
