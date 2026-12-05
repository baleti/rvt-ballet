import sys; sys.path.insert(0,'~/rvt-research/write-lab')
import wledit
e=wledit.Editor(sys.argv[1])
for i in map(int,sys.argv[2:]): print(i,e.trace(i)[0])
