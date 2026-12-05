#!/usr/bin/env python3
"""sg_open_rows.py YEAR : Revit API open (api_stage, audit off then on) of generated/sg/<YEAR>_writer_sg<row>.rte for every row of tools/sg_rows.py; prints savegate-ledger lines  sha8<TAB>RVT<YEAR><TAB>row<TAB>OPEN_OK|FAIL ...<TAB>date  and appends them to generated/sg/ledger_<YEAR>.tsv"""
import sys,os,time,hashlib; WL=os.path.expanduser('~/rvt-research/write-lab'); sys.path.insert(0,WL+'/campaign'); os.environ['STAGEB']='1'
import stages
Y=int(sys.argv[1]); rows=['edit_wall_move','edit_param_mark','edit_col','edit_win','edit_door','edit_floor','edit_text','edit_dline']
for row in rows:
    f='%s/generated/sg/%d_writer_sg%s.rte'%(WL,Y,row.replace('_',''))
    if not os.path.exists(f): print('missing',row); continue
    sha=hashlib.sha256(open(f,'rb').read()).hexdigest()[:8]; res=[]
    for audit in (False,True):
        r=stages.api_stage(Y,f,audit,'sgr%s%s'%(row[5:8],'a' if audit else 'n')); res.append(('audit' if audit else 'plain', r['ok'], r.get('err') or '', r.get('attempts')))
    ok=all(x[1] for x in res); line='\t'.join([sha,'RVT%d'%Y,row,'OPEN_OK' if ok else 'FAIL '+str(res),time.strftime('%Y-%m-%d')])
    print(line,flush=True); open('%s/generated/sg/ledger_%d.tsv'%(WL,Y),'a').write(line+'\n')
