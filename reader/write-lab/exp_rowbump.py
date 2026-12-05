"""c3x-opusdiag 2026-11-23 experiment: set ONE existing element's ElemTable row f1,f2 (no record change), single-variable split of VM cases53.
usage: exp_rowbump.py seed out --id N --ep E [--part P]"""
import sys,os,struct,argparse; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__))); import rvtgen
ap=argparse.ArgumentParser(); ap.add_argument('seed'); ap.add_argument('out'); ap.add_argument('--id',type=int,required=True); ap.add_argument('--ep',type=int,required=True); ap.add_argument('--part'); ap.add_argument('--f1only',default='',help='comma ids whose f1 only is set to --ep (Revit twin: re-saved unchanged copies)')
a=ap.parse_args()
import gen_fill_rules as R
g=rvtgen.Gen(a.seed,part=a.part or R.newest_element_partition(a.seed)); W=g.W; RW=g.RW; _orig=g.e.global_edit
def bump(raw):
    n=struct.unpack_from('<I',raw,2)[0]; out=bytearray(raw); hit=0
    for k in range(n):
        o=6+RW*k
        if int.from_bytes(out[o:o+W],'little',signed=True)==a.id: print('row before',struct.unpack_from('<3I',out,o+8)); struct.pack_into('<2I',out,o+12,a.ep,a.ep); hit+=1
        elif str(int.from_bytes(out[o:o+W],'little',signed=True)) in a.f1only.split(','): print('f1 before',struct.unpack_from('<3I',out,o+8)); struct.pack_into('<I',out,o+12,a.ep); hit+=100
    if hit%100!=1 or hit//100!=len([x for x in a.f1only.split(',') if x]): sys.exit('REFUSED: row hits %d for %d / %s'%(hit,a.id,a.f1only))
    return bytes(out)
_orig('Global/ElemTable',bump)      # commit() with no new elements never edits ElemTable itself
g.commit(a.out); print('ok',a.out)
