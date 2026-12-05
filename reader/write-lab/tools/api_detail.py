#!/usr/bin/env python3
"""api_detail.py YEAR FILE [audit 0|1] : api_stage with the whole result printed (ok, err, cmp, dialogs, failures, tail of the job output)"""
import sys,os; WL=os.path.expanduser('~/rvt-research/write-lab'); sys.path.insert(0,WL+'/campaign'); os.environ['STAGEB']='1'
import stages
r=stages.api_stage(int(sys.argv[1]),os.path.abspath(sys.argv[2]),sys.argv[3]=='1' if len(sys.argv)>3 else False,'apid')
for k in ('ok','err','attempts','cmp','phase','dialogs','failures','wallgeom','bboxnull','sec'): print(k,r.get(k))
print((r.get('out') or '')[-1200:]); print((r.get('journal') or '')[-600:])
