import sys,struct,math,collections; sys.path.insert(0,'~/rvt-research/write-lab')
import rvtgen
a=rvtgen.Gen(sys.argv[1]).template(606069)['item']; b=rvtgen.Gen(sys.argv[2]).template(606069)['item']
SH=-357; ang=math.radians(30); c,s=math.cos(ang),math.sin(ang); ox,oy=-70.0,19.208333333333510
def D(x,o): return struct.unpack_from('<d',x,o)[0]
stats=collections.Counter(); unexpl=[]
o=8104
while o+24<=len(a) and o+SH+24<=len(b):
    p=struct.unpack_from('<3d',a,o); q=struct.unpack_from('<3d',b,o+SH)
    ok=all(v==v and abs(v)<1e6 for v in p+q)
    if ok and abs(p[0])<1000 and abs(p[1])<1000:
        # point rotation
        rx=ox+c*(p[0]-ox)-s*(p[1]-oy); ry=oy+s*(p[0]-ox)+c*(p[1]-oy)
        vx=c*p[0]-s*p[1]; vy=s*p[0]+c*p[1]
        if p==q and a[o:o+24]==b[o+SH:o+SH+24]: stats['same']+=1; o+=8; continue
        if abs(rx-q[0])<1e-6 and abs(ry-q[1])<1e-6 and abs(p[2]-q[2])<1e-9: stats['point']+=1; print('point',o,[round(v,4) for v in p],'->',[round(v,4) for v in q]); o+=24; continue
        if abs(vx-q[0])<1e-6 and abs(vy-q[1])<1e-6 and abs(p[2]-q[2])<1e-9 and abs(p[0]**2+p[1]**2+p[2]**2-1)<1e-6: stats['vec+']+=1; print('vec+',o,[round(v,4) for v in p],'->',[round(v,4) for v in q]); o+=24; continue
        wx=c*p[0]+s*p[1]; wy=-s*p[0]+c*p[1]
        if abs(wx-q[0])<1e-6 and abs(wy-q[1])<1e-6 and abs(p[2]-q[2])<1e-9 and abs(p[0]**2+p[1]**2+p[2]**2-1)<1e-6: stats['vec-']+=1; o+=24; continue
    o+=8
print(stats)
