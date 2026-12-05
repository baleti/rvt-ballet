"""compare the BRep vertex block of original vs Revit-rotated item (offline): list doubles triples at the BRep stride and their rotated images"""
import sys,struct,math; sys.path.insert(0,'~/rvt-research/write-lab')
import rvtgen
a=rvtgen.Gen(sys.argv[1]).template(606069)['item']; b=rvtgen.Gen(sys.argv[2]).template(606069)['item']
def tr(x,o): return [round(v,4) for v in struct.unpack_from('<3d',x,o)]
print('orig  8136+276k:',[tr(a,8136+276*k) for k in range(6)])
print('rot   7779+276k:',[tr(b,7779+276*k) for k in range(6)])
ang=math.radians(30); c,s=math.cos(ang),math.sin(ang)
print('expected rotate of orig vertices about (-70,19.2083):')
for k in range(6):
    x,y,z=tr(a,8136+276*k); dx,dy=x+70,y-19.208333; print('  ',round(-70+c*dx-s*dy,4),round(19.208333+s*dx+c*dy,4),z)
