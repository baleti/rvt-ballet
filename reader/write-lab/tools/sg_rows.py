#!/usr/bin/env python3
"""sg_rows.py YEAR [rows] : savegate edit-matrix pairs from specs/full_<YEAR>.json: A = full scene, B = one edit; B is written through savegate save_as with the element-level declaration
(ids whose manifest row differs) and copied to generated/sg/<YEAR>_writer_sg<row>.rte ; prints one line per row (SAVED/REFUSED). The Revit open of each output is queued separately (pipeline/enqueue.sh ... open_test.py)."""
import sys,os,json,copy,subprocess,hashlib; WL=os.path.expanduser('~/rvt-research/write-lab'); sys.path[:0]=[os.path.expanduser('~/src/savegate'),WL]
import savegate as sg
from savegate.adapters import RvtAdapter
from savegate import rvt_elements as E
Y=int(sys.argv[1]); only=sys.argv[2].split(',') if len(sys.argv)>2 else None
base=json.load(open('%s/specs/full_%d.json'%(WL,Y)))
def v_wall_move(d): w=[w for w in d['walls'] if w['id']=='u_south'][0]; w['from']=[w['from'][0],w['from'][1]+1]; w['to']=[w['to'][0],w['to'][1]+1]
def v_param_mark(d): d['walls'][0]['mark']='W1X'
def v_col(d): d['columns'][0]['x']+=2
def v_win(d): d['windows'][0]['offset']+=1
def v_door(d): d['doors'][0]['offset']+=1
def v_floor(d): d['floors'][0]['width']-=2
def v_text(d): d['text'][0]['text']+=' v2'
def v_dline(d): d['detail_lines'][0]['to']=[d['detail_lines'][0]['to'][0]-2,d['detail_lines'][0]['to'][1]]
ROWS={'edit_wall_move':v_wall_move,'edit_param_mark':v_param_mark,'edit_col':v_col,'edit_win':v_win,'edit_door':v_door,'edit_floor':v_floor,'edit_text':v_text,'edit_dline':v_dline}
out='%s/generated/sg'%WL; os.makedirs(out,exist_ok=True); tmp='%s/generated/sgtmp'%WL; os.makedirs(tmp,exist_ok=True)
def build(spec,name):
    p='%s/%s.json'%(tmp,name); json.dump(spec,open(p,'w')); f='%s/%s.rte'%(tmp,name)
    r=subprocess.run([WL+'/rvt-write','scene',p,f],capture_output=True,text=True,cwd=WL)
    assert 'RESULT PASS' in r.stdout,r.stdout[-300:]+r.stderr[-300:]
    return f,json.load(open(f+'.json'))
fa,ma=build(base,'A_%d'%Y)
def rows_of(m):
    d={}
    for k,v in m.items():
        if k in('parts','names','edited','rephased') or not isinstance(v,list): continue
        for r in v:
            if isinstance(r,list) and r and isinstance(r[0],int): d[(k,r[0])]=json.dumps(r,sort_keys=True)
    return d
RA=rows_of(ma)
os.environ['SAVEGATE_JOURNAL']=tmp+'/journal'; cfg=sg.Config(allow_overwrite=True,require_gate=False)
for row,fn in ROWS.items():
    if only and row not in only: continue
    spec=copy.deepcopy(base); fn(spec)
    try: fb,mb=build(spec,'B_%s_%d'%(row,Y))
    except AssertionError as e: print(row,'BUILD-FAIL',str(e)[:120]); continue
    RB=rows_of(mb); ids=sorted({i for (k,i) in set(RA)|set(RB) if RA.get((k,i))!=RB.get((k,i))})
    src=tmp+'/src_%s.rte'%row; open(src,'wb').write(open(fa,'rb').read()); dst='%s/%d_writer_sg%s.rte'%(out,Y,row.replace('_',''))
    try:
        with sg.open_doc(src,RvtAdapter(elements_fn=E.elements),cfg) as doc: sg.save_as(doc,open(fb,'rb').read(),dst,{'modified':['el:%d'%i for i in ids]},overwrite=True)
        print(row,'SAVED',hashlib.sha256(open(dst,'rb').read()).hexdigest()[:8],'declared',ids[:6],len(ids),flush=True)
    except Exception as e:
        print(row,'REFUSED(first declaration)',type(e).__name__,str(e)[:110],flush=True)
        EA=E.elements(open(fa,'rb').read()); EB=E.elements(open(fb,'rb').read()); ids2=sorted(i for i in set(EA)|set(EB) if json.dumps(EA.get(i),sort_keys=True,default=str)!=json.dumps(EB.get(i),sort_keys=True,default=str))
        try:
            with sg.open_doc(src,RvtAdapter(elements_fn=E.elements),cfg) as doc: sg.save_as(doc,open(fb,'rb').read(),dst,{'modified':['el:%d'%i for i in ids2]},overwrite=True)
            print(row,'SAVED with element-diff declaration',hashlib.sha256(open(dst,'rb').read()).hexdigest()[:8],len(ids2),'elements differ',ids2[:6],flush=True)
        except Exception as e2: print(row,'REFUSED again',type(e2).__name__,str(e2)[:160],flush=True)
