"""prof_save.py FILEID: cProfile of the full rvtedit no-op run (load + save + strict gate) with the fast patches; top cumulative entries."""
import sys,os,cProfile,pstats
sys.path[:0]=['patches','.','mx','~/rvt-research/write-lab','~/rvt-research']
import mx
S=mx.load_manifest()[sys.argv[1]]; os.environ['YEAR']=str(S['year'] if S['year']<2025 else 2026); os.environ['RVTEDIT_GATE']='strict'
import importlib.util,rvtw,rvtw_fast_members as F; rvtw.members=F.members; rvtw.read_member=F.read_member
sp=importlib.util.spec_from_file_location('wlpart','patches/wlpart_fast.py'); wp=importlib.util.module_from_spec(sp); sys.modules['wlpart']=wp; sp.loader.exec_module(wp)
out='/tmp/claude-1000/ps_%d.rvt'%os.getpid(); sys.argv=['rvtedit.py',S['path'],out]
pr=cProfile.Profile(); pr.enable()
try:
    import runpy; runpy.run_path('rvtedit.py',run_name='__main__')
except SystemExit: pass
pr.disable(); pstats.Stats(pr).sort_stats('tottime').print_stats(12)
if os.path.exists(out): os.remove(out)
