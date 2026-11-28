import sys,pickle,collections,time,struct
from upcodec import LDec,Enc,decode_obj
import rvt_decode as D
from sch import schema
import rvt_es as ES
def codec(path):
    cls,_=schema(path); d=LDec(D.Schema(cls),idsize=4)
    try: d.es_schemas=ES.load(path)[0]
    except Exception: d.es_schemas={}
    return d,Enc(cls,4,d.es_schemas)
if __name__=='__main__':
    path,pk=sys.argv[1],sys.argv[2]; d,e=codec(path); A,HA,na=pickle.load(open(pk,'rb'))
    st=collections.Counter(); bad=collections.Counter(); t=time.time()
    for eid,rs in A.items():
        for (cn,_,body,_) in rs:
            if len(body)<2: st['empty']+=1; continue
            try:
                o,q=decode_obj(d,body,0)
                if q!=len(body): st['short']+=1; bad[cn]+=1; continue
                r=e.obj(o)
                if r==body: st['rt_ok']+=1
                else: st['rt_bad']+=1; bad[cn]+=1
            except Exception as ex: st['exc']+=1; bad[(cn,str(ex)[:60])]+=1
    print(st,round(time.time()-t)); print(bad.most_common(10))
    for g in ['Global_Latest','Global_DocumentIncrementTable']:
        b=open(sys.argv[3]+g,'rb').read(); o,q=decode_obj(d,b,0,[1]); r=e.obj(o); print(g,len(b),q,'rt',r==b[:q], b[q:].hex())
