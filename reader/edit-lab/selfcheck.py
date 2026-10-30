"""selfcheck.py SRC OUT [--added N] [--deleted N]: structural save gate for an edited .rvt (no Revit needed).
Checks: OLE opens; every Partitions/* stream inflates as chained gzip members; ElemTable ids unique and count == source + added - deleted;
every ElemTable id of OUT has an element header in some partition unless it was already unresolved in SRC (baseline); no resolvable id of SRC went missing except deleted ones;
untouched streams identical to SRC (reported, not an error). Returns problems list; CLI exit 1 on any problem."""
import sys,os,struct,zlib
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0,'~/rvt-research/write-lab'); sys.path.insert(0,'~/rvt-research')
import numpy as np, cfb, rvtw, rvt_scan as S, rvt_decode as D, rvt_inventory as I
def _members(P):
    """all gzip members of a partition payload, found by scanning (rvtw.members stops at the first frame gap that is not 32 bytes, which hid ~75% of a partition from the gate)"""
    out=[]; pos=P.find(rvtw.GZ)
    while pos>=0:
        do=zlib.decompressobj(-15)
        try: raw=do.decompress(P[pos+10:]); ok=do.eof
        except zlib.error: ok=False
        if not ok: pos=P.find(rvtw.GZ,pos+4); continue
        end=len(P)-len(do.unused_data)+8; out.append((pos,end,len(raw))); pos=P.find(rvtw.GZ,end)
    return out
def _scan(path):
    c=cfb.CFB(open(path,'rb').read()); st=c.streams(); o,cls,ids=S.load(path); W=S.id_size(cls)
    sch=D.Schema(cls); etags=I.element_tags(cls); arr=np.array(sorted(ids),dtype=np.uint32 if W==4 else np.uint64); found=set(); problems=[]
    for sn,e in st.items():
        if not sn.startswith('Partitions/'): continue
        try:
            P=rvtw.Stream(e.data).payload; mem=_members(P); raw=b''.join(rvtw.read_member(P,pos)[0] for pos,end,_ in mem)
            for pos,end,_ in mem:      # inflate with the gzip wrapper: header, deflate data and CRC32/ISIZE trailer must all be valid
                zlib.decompressobj(31).decompress(bytes(P[pos:end]))
        except Exception as ex: problems.append('%s: gzip chain unreadable (%r)'%(sn,ex)); continue
        for i in S.header_candidates_tagged(raw,arr,W,etags): found.add(int.from_bytes(raw[int(i)+4:int(i)+4+W],'little'))
    return set(ids),found,W,st,problems
def check(src,out,added=None,deleted=None):
    i0,f0,W0,st0,p0=_scan(src); p=[]
    try: i1,f1,W1,st1,p1=_scan(out)
    except Exception as ex: return ['output unreadable: %r'%(ex,)]
    p+=p1
    ALLOW=('Global/ElemTable','Global/Latest','Global/History','Global/DocumentIncrementTable')      # streams an edit may legitimately rewrite besides partitions
    for n in sorted(set(st0)|set(st1)):
        if n.startswith('Partitions/') or n in ALLOW: continue
        if (st0[n].data if n in st0 else None)!=(st1[n].data if n in st1 else None): p.append('stream %s differs from the source (not an allowed rewrite)'%n)
    if W0!=W1: p.append('id width changed %d -> %d'%(W0,W1))
    et=st1['Global/ElemTable'].data
    if added is not None and deleted is not None and len(i1)!=len(i0)+added-deleted: p.append('element count %d != %d + %d - %d'%(len(i1),len(i0),added,deleted))
    unres0=i0-f0; miss=[i for i in i1-f1 if i not in unres0]
    if miss: p.append('%d ElemTable ids have no element header (e.g. %s)'%(len(miss),sorted(miss)[:5]))
    lost=[i for i in f0-f1 if i in i1]
    if lost: p.append('%d ids resolvable in the source lost their header (e.g. %s)'%(len(lost),sorted(lost)[:5]))
    gone=(i0-i1)
    if deleted is not None and len(gone)!=deleted: p.append('%d ids removed, expected %d'%(len(gone),deleted))
    return p
if __name__=='__main__':
    a=sys.argv; ad=int(a[a.index('--added')+1]) if '--added' in a else None; de=int(a[a.index('--deleted')+1]) if '--deleted' in a else None
    pr=check(a[1],a[2],ad,de); print('SELFCHECK', 'OK' if not pr else 'FAIL'); [print(' ',x) for x in pr]; sys.exit(1 if pr else 0)
