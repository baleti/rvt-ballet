import sys,time; sys.path.insert(0,'~/rvt-research/write-lab')
import wledit,resource
t=time.time(); e=wledit.Editor(sys.argv[1]); print('load',time.time()-t, resource.getrusage(resource.RUSAGE_SELF).ru_maxrss//1024,'MB')
eid=int(sys.argv[2])
for pn,i,r,log,q in e.m.find(eid):
    print(pn,i,q,r['class'],len(log))
    for l in log:
        if 'aram' in l[1] or 'tring' in l[1] or 'ame' in l[1]: print(l[1],l[2]-i,l[3]-i,repr(l[4])[:80])
