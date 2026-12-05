"""Probe (offline): apply the 3 insertions of a link-instance add (templates cut from the Revit-made la_a2 decompressed partition, /tmp pa.bin/pb.bin from item 44-48) to la_a1 Partitions/23 with write-lab wlpart.Partition(hs=20); usage: probe.py 20. Result 2026-11-20: decompressed partition == la_a2 byte for byte (88757213 B); compressed bytes differ (our deflate), header counters still to set."""
import sys,olefile,zlib
sys.path[:0]=['~/rvt-research','~/rvt-research/write-lab']
import rvtw,wlpart
def raw(f,n): return olefile.OleFileIO(f).openstream('Partitions/%d'%n).read()
GZ=b'\x1f\x8b\x08\x00'
def cat(x):
    out=[];i=x.find(GZ)
    while i>=0:
        d=zlib.decompressobj(31); out.append(d.decompress(x[i:])); i=x.find(GZ,i+4)
    return b''.join(out)
a=open('/tmp/claude-1000/pa.bin','rb').read(); b=open('/tmp/claude-1000/pb.bin','rb').read()
stubs=b[:390]; bodies=b[5157488+390:5157488+390+6032]; tab=b[28491828+390+6032:28491828+390+6032+44]
st=rvtw.Stream(raw('la_a1.rvt',23)); pt=wlpart.Partition(st,hs=int(sys.argv[1]))
pt.replace(0,0,stubs); pt.replace(5157488,0,bodies); pt.replace(28491828,0,tab)
payload=pt.rebuild(); print(type(payload),len(payload))
if isinstance(payload,tuple): payload=payload[0]
got=cat(payload); print('decompressed equal to la_a2:',got==b,len(got),len(b))
want=rvtw.Stream(raw('la_a2.rvt',24)).payload
print('payload bytes equal:',payload==want,len(payload),len(want))
if payload!=want:
    d=[i for i in range(min(len(payload),len(want))) if payload[i]!=want[i]]; print(len(d),d[:15])
