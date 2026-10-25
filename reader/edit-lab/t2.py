import sys; sys.path.insert(0,'~/rvt-research/write-lab')
import rvtgen
src,dst=sys.argv[1:3]; ops=sys.argv[3:]
g=rvtgen.Gen(src)
for o in ops:
    k,*a=o.split(':')
    if k=='str': print(g.e.set_string(int(a[0]),'ParamValueAString.m_value',a[2],match=a[1]))
    elif k=='del': g.delete(int(a[0]))
g.commit(dst); print('saved')
