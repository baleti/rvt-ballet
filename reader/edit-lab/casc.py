import sys,os; sys.path.insert(0,'~/rvt-research/edit-lab'); os.environ['PART']=sys.argv[2]
import rvtedit
ed=rvtedit.Edit(sys.argv[1]); print(ed.cascade(int(sys.argv[3])))
