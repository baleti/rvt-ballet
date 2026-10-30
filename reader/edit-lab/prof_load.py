"""prof_load.py FILEID: cProfile of rvtedit.Edit(src) load (the dominant cost on big files); prints top cumulative entries and RSS."""
import sys,os,cProfile,pstats,resource
sys.path[:0]=['.','mx','~/rvt-research/write-lab','~/rvt-research']
import mx
S=mx.load_manifest()[sys.argv[1]]; os.environ['YEAR']=str(S['year'] if S['year']<2025 else 2026)
if os.environ.get('FASTMEM'):      # patches/rvtw_fast_members.py monkeypatched in before anything imports rvtw's functions
    sys.path.insert(0,'patches'); import rvtw,rvtw_fast_members as F; rvtw.members=F.members; rvtw.read_member=F.read_member
    sys.path.insert(0,'~/rvt-research/write-lab'); import importlib.util; sp=importlib.util.spec_from_file_location('wlpart','patches/wlpart_fast.py'); wp=importlib.util.module_from_spec(sp); sys.modules['wlpart']=wp; sp.loader.exec_module(wp)
import rvtedit
pr=cProfile.Profile(); pr.enable(); ed=rvtedit.Edit(S['path']); pr.disable()
pstats.Stats(pr).sort_stats('cumulative').print_stats(18)
print('maxrss MB',resource.getrusage(resource.RUSAGE_SELF).ru_maxrss//1024)
