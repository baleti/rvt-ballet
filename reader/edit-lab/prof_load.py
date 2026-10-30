"""prof_load.py FILEID: cProfile of rvtedit.Edit(src) load (the dominant cost on big files); prints top cumulative entries and RSS."""
import sys,os,cProfile,pstats,resource
sys.path[:0]=['.','mx','~/rvt-research/write-lab','~/rvt-research']
import mx
S=mx.load_manifest()[sys.argv[1]]; os.environ['YEAR']=str(S['year'] if S['year']<2025 else 2026)
import rvtedit
pr=cProfile.Profile(); pr.enable(); ed=rvtedit.Edit(S['path']); pr.disable()
pstats.Stats(pr).sort_stats('cumulative').print_stats(18)
print('maxrss MB',resource.getrusage(resource.RUSAGE_SELF).ru_maxrss//1024)
