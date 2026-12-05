import sys; sys.path.insert(0,'~/rvt-research/write-lab')
import wledit
src,dst,eid,old,new=sys.argv[1],sys.argv[2],int(sys.argv[3]),sys.argv[4],sys.argv[5]
e=wledit.Editor(src); print(e.set_string(eid,'ParamValueAString.m_value',new,match=old)); e.save(dst)
