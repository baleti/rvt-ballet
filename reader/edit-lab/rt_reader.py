import sys,os,json; sys.path.insert(0,os.path.expanduser('~/rvt-research'))
import rvt_geometry as GG
f=sys.argv[1]; idx=GG.file_geometry_index(f); print('elements',len(idx))
for i in (1028040,1028041,606163,606069):
    r=GG.element_geometry(f,i); print(i,r['class'],r['confidence'],r.get('bbox'))
print('deleted present:',[i for i in (585255,589763,590073,795062,861731,866623,867894,886430) if i in idx])
