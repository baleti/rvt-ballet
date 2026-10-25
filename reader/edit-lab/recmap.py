"""recmap.py FILE OUT.pkl : {id: (hdr,rec,item?)} raw bytes per element (via write-lab Gen.locate)"""
import sys,pickle,hashlib; sys.path.insert(0,'~/rvt-research/write-lab')
import rvtgen
g=rvtgen.Gen(sys.argv[1]); bj=g.bj; out={}
for tid in sorted(g.e.m.ids):
    try:
        L=g.locate(tid); hk,hl=L['hdr']; i,ln=L['rec']
        H=lambda b: hashlib.md5(bytes(b)).hexdigest(); out[tid]=(H(bj[hk:hk+hl]),H(bj[i:i+ln]),ln,[H(bj[s:s+l]) for s,l in L["zone"]])
    except Exception as ex: out[tid]=('ERR',str(ex))
pickle.dump(out,open(sys.argv[2],'wb')); print(len(out))
