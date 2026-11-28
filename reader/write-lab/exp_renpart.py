"""c3x-opusdiag 2026-11-28 lab: rename one Partitions/N stream to M (single variable; VM cases64: /34 -> /35 made Revit 2025 keep the superseded Family). usage: exp_renpart.py IN OUT N M"""
import os,sys,struct
for p in ('~/rvt-research/write-lab','~/rvt-research/edit-lab','~/rvt-research'): sys.path.insert(0,os.path.expanduser(p))
import wledit
i,o,N,M=sys.argv[1:5]; assert os.path.realpath(i)!=os.path.realpath(o)
ed=wledit.Editor(i); S=ed.m.c.streams(); assert 'Partitions/'+M not in S and len(N)==len(M) and int(M)>max(int(n.split('/')[1]) for n in S if n.startswith('Partitions/'))-1
e=S['Partitions/'+N]; raw=bytearray(e.raw); nb=M.encode('utf-16le')+b'\0\0'
assert raw[0:len(nb)]==N.encode('utf-16le')+b'\0\0'
raw[0:64]=nb+b'\0'*(64-len(nb)); raw[64:66]=struct.pack('<H',len(nb)); e.raw=bytes(raw); e.name=M
ed.save(o); print('renamed',N,'->',M,o)
