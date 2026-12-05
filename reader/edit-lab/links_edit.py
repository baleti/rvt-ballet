"""link edit helpers on top of rvtedit.Edit (RvtLinkSymbol path strings). usage: links_edit.py SRC DST EID NEWPATH [--absolute-display NEWDISPLAY]"""
import sys,os,struct
sys.path.insert(0,os.path.expanduser('~/rvt-research/edit-lab')); sys.path.insert(0,os.path.expanduser('~/rvt-research'))
import rvtedit
def check_path(p):
    """refuse link paths the writer cannot prove safe: empty/blank, control chars (NUL included), absurd length"""
    if not isinstance(p,str) or not p.strip() or any(ord(c)<32 for c in p) or len(p)>32000:
        raise ValueError('link path refused: must be non-empty, free of control chars/NUL, <=32000 chars')
def check_offset(*v, limit=105600.0):
    """refuse non-finite or beyond-Revit-limit (20 miles in feet) link placements"""
    import math
    for x in v:
        if not isinstance(x,(int,float)) or not math.isfinite(x) or abs(x)>limit:
            raise ValueError('link placement refused: values must be finite and within 20 miles (105600 ft)')
def enc(s):
    b=s.encode('utf-16le'); return struct.pack('<I',len(b)//2)+b      # prefix counts UTF-16 code units (astral = 2)
def set_link_path(ed,eid,new,display=None,pathtype=None,relative=None):
    """new = file name / relative path (ModelPath.m_path, ref Path); display = ExternalResourceRef.m_displayPath (default new).
    relative=True: Revit writes a relative link with backslashes ('sub\\T24.rvt', converted here) and the ABSOLUTE path as display (pass display='C:\\proj\\sub\\T24.rvt'); with forward slashes
    or a relative display the link reports Loaded but GetLinkDocument is null (Revit 2024)."""
    check_path(new)
    if display is not None: check_path(display)
    if relative: new=new.replace('/','\\')
    log=ed.g.e.trace(eid)[3]; edits=[]
    for i,l in enumerate(log):
        n=l[1]
        if n in('ModelPath.m_path','RvtLinkConversionData.m_path'): edits.append((l[2],l[3]-l[2],enc(new)))
        elif n=='ExternalResourceRef.m_displayPath': edits.append((l[2],l[3]-l[2],enc(display or new)))
        elif n=='std::pair< AString, AString >.second' and i>0 and log[i-1][1]=='std::pair< AString, AString >.first' and log[i-1][4]=='Path': edits.append((l[2],l[3]-l[2],enc(new)))
        elif pathtype and n=='std::pair< AString, AString >.second' and i>0 and log[i-1][4]=='PathType': edits.append((l[2],l[3]-l[2],enc(pathtype)))
    if relative is not None:      # RvtLinkSymbol.m_relative (1 byte): 1 for a link whose path is relative to the host
        for l in log:
            if l[1]=='RvtLinkSymbol.m_relative': edits.append((l[2],l[3]-l[2],bytes([1 if relative else 0])))
    ed._rec_edit(eid,edits); return len(edits)
if __name__=='__main__':
    src,dst,eid,new=sys.argv[1:5]; ed=rvtedit.Edit(src)
    print(set_link_path(ed,int(eid),new,sys.argv[5] if len(sys.argv)>5 else None)); ed.save(dst)

def td_patch(raw,eid,newpath=None,absolute=None,pathtype=None,state=None):
    """pure: TransmissionData stream bytes -> patched bytes. Length field = len(xml chars)+2; Revit leaves a stale tail after the document and it must be kept apart from the length."""
    import re
    xo=raw[4:].decode('utf-16le'); _end=xo.index('</TransmissionData>')+len('</TransmissionData>'); x=xo[:_end]; tail=xo[_end:]
    def blk(m):
        b=m.group(0)
        if '<ElementId>%d</ElementId>'%eid not in b: return b
        def sub(tag,v):
            nonlocal b
            if v is not None: b=re.sub('<%s>.*?</%s>'%(tag,tag),lambda _:'<%s>%s</%s>'%(tag,v,tag),b)
        sub('LastSavedPath',newpath); sub('DesiredPath',newpath); sub('LastSavedAbsolutePath',absolute if absolute is not None else newpath)
        sub('LastSavedPathType',pathtype); sub('DesiredPathType',pathtype); sub('LastSavedLoadState',state); sub('DesiredLoadState',state)
        return b
    x=re.sub(r'<ExternalFileReference>.*?</ExternalFileReference>',blk,x,flags=re.S)
    return struct.pack('<I',len(x.encode('utf-16le'))//2+2)+(x+tail).encode('utf-16le')

def td_set(path,eid,newpath=None,absolute=None,pathtype=None,state=None):
    """rewrite the TransmissionData external-file-reference block of element eid (in place on PATH)"""
    sys.path.insert(0,os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','write-lab')); import cfb
    c=cfb.CFB(open(path,'rb').read()); e=c.streams()['TransmissionData']
    e.data=td_patch(e.data,eid,newpath,absolute,pathtype,state); cfb.write(c,path)

def set_instance_transform(ed,eid,dx=0,dy=0,dz=0,rot_deg=0.0,absolute=False):
    """RvtLinkInstance: Trf.m_3x3 (rows) + Trf.m_or. Relative: translate by (dx,dy,dz) after rotating about Z by rot_deg around the current origin."""
    import math
    log=ed.g.e.trace(eid)[3]; bj=ed.g.bj
    l3=[l for l in log if l[1]=='Trf.m_3x3'][0]; lo=[l for l in log if l[1]=='Trf.m_or'][0]
    m=list(struct.unpack_from('<9d',bj,l3[2])); o=list(struct.unpack_from('<3d',bj,lo[2]))
    if rot_deg:
        c,s=math.cos(math.radians(rot_deg)),math.sin(math.radians(rot_deg))
        R=[[c,-s,0],[s,c,0],[0,0,1]]; M=[m[0:3],m[3:6],m[6:9]]
        # rotating the placement: new basis = R * old basis (basis vectors are the columns or rows: rotate both consistently by checking orientation)
        M=[[sum(R[i][k]*M[k][j] for k in range(3)) for j in range(3)] for i in range(3)]; m=[x for r in M for x in r]
        o=[R[0][0]*o[0]+R[0][1]*o[1],R[1][0]*o[0]+R[1][1]*o[1],o[2]]
    o=[dx,dy,dz] if absolute else [o[0]+dx,o[1]+dy,o[2]+dz]
    check_offset(rot_deg,*o)
    ed._rec_edit(eid,[(l3[2],72,struct.pack('<9d',*m)),(lo[2],24,struct.pack('<3d',*o))])

def set_cad_path(ed,eid,new_full,display=None):
    """CAD link/import type (MasterImportSymbol): ImportFileData.m_fullName / m_fileNameOnly / ExternalResourceRef.m_displayPath and the Path pair"""
    import ntpath
    check_path(new_full)
    if display is not None: check_path(display)
    log=ed.g.e.trace(eid)[3]; edits=[]
    for i,l in enumerate(log):
        n=l[1]
        if n=='ImportFileData.m_fullName': edits.append((l[2],l[3]-l[2],enc(new_full)))
        elif n=='ImportFileData.m_fileNameOnly': edits.append((l[2],l[3]-l[2],enc(ntpath.basename(new_full))))
        elif n=='ExternalResourceRef.m_displayPath': edits.append((l[2],l[3]-l[2],enc(display or new_full)))
        elif n=='std::pair< AString, AString >.second' and i>0 and log[i-1][1]=='std::pair< AString, AString >.first' and log[i-1][4]=='Path': edits.append((l[2],l[3]-l[2],enc(new_full)))
    ed._rec_edit(eid,edits); return len(edits)

def add_link_instance(ed,src_inst,dx=0.0,dy=0.0,dz=0.0,name=None):
    """new RvtLinkInstance = clone of src_inst translated by (dx,dy,dz) and registered; the instance name (unique per link type) defaults to str(old+1)
    (a one-character name is patched in place). Verified in Revit 2024 on a Revit-made file (single partition); pre-2024 hosts reject any insertion (4-byte ids)."""
    g=ed.g; nid=ed.clone_raw(src_inst); ed._register(src_inst,nid)
    log=g.e.trace(src_inst)[3]; base=log[0][2]-22; hd,rec,it,n=g.new[-1]; rec=bytearray(rec); shift=0
    for l in log:
        if l[1]=='RvtLinkInstance.m_name':
            old=bytes(rec[l[2]-base+4:l[3]-base]).decode('utf-16le'); new=name or str(int(old)+1)
            rec[l[2]-base:l[3]-base]=struct.pack('<I',len(new.encode('utf-16le'))//2)+new.encode('utf-16le'); shift=len(new.encode('utf-16le'))-len(old.encode('utf-16le'))      # later fields move by shift
        if l[1]=='Trf.m_or':
            o=l[2]-base+shift; x,y,z=struct.unpack_from('<3d',rec,o); struct.pack_into('<3d',rec,o,x+dx,y+dy,z+dz)
    g.new[-1]=(hd,g.stamp(bytes(rec)),it,n); return nid      # stamp: record length word + adler32 recomputed after the edit

def save_atomic(ed,dst):
    """save to a temp file in the destination directory, fsync, then os.replace: an interrupted save never leaves a half-written .rvt (dst may be the source file itself)"""
    import tempfile
    d=os.path.dirname(os.path.abspath(dst)); fd,tmp=tempfile.mkstemp(prefix='.rvtedit-',suffix='.tmp',dir=d); os.close(fd)
    try:
        ed.save(tmp)
        bad=empty_partition_members(tmp)
        if bad: raise ValueError('refusing to write %s: partition member(s) %s are empty (Revit asks to recover such files; delete fewer added elements per save)'%(dst,bad))
        with open(tmp,'rb') as f: os.fsync(f.fileno())
        os.replace(tmp,dst)
    except BaseException:
        if os.path.exists(tmp): os.remove(tmp)
        raise

def target_problem(path):
    """None if `path` looks like a readable Revit file (exists, non-empty, compound file with BasicFileInfo); else a reason string.
    Revit 2024 refuses to OPEN a host whose link target is truncated, random or empty (Software problem / Unspecified error), so callers should check before relinking to a local file."""
    sys.path.insert(0,os.path.expanduser('~/rvt-research/write-lab')); import cfb
    if not os.path.isfile(path): return 'missing'
    if os.path.getsize(path)==0: return 'empty'
    try:
        c=cfb.CFB(open(path,'rb').read()); s=c.streams()
    except Exception as e: return 'not a compound file (%s)'%type(e).__name__
    if 'BasicFileInfo' not in s: return 'no BasicFileInfo stream'
    try:
        import olefile,io; o=olefile.OleFileIO(io.BytesIO(open(path,'rb').read()))      # allocation table must not point past the end of the file (truncated copy)
        used=[i for i,v in enumerate(o.fat) if v!=0xFFFFFFFF]
        if used and (max(used)+2)*o.sectorsize>os.path.getsize(path): return 'truncated (allocation table beyond end of file)'
    except ImportError: pass
    return None
def _latest_remove_ids(raw,ids,known):
    """drop ids from every Global/Latest id-list [count u32][ids u64 ascending, all known elements] that contains one of them"""
    lists={}
    for tid in ids:
        b=struct.pack('<Q',tid); k=-1
        while True:
            k=raw.find(b,k+1)
            if k<0: break
            for j in range(0,20000):
                s=k-8*j
                if s<4: break
                n=struct.unpack_from('<I',raw,s-4)[0]
                if n<j+1 or n>20000 or s+8*n>len(raw): continue
                l=struct.unpack_from('<%dQ'%n,raw,s)
                if list(l)==sorted(l) and all(i in known for i in l): lists[s]=(n,l); break
    out=bytearray(raw)
    for s,(n,l) in sorted(lists.items(),reverse=True):
        keep=[i for i in l if i not in ids]; out[s-4:s+8*n]=struct.pack('<I',len(keep))+b''.join(struct.pack('<Q',i) for i in keep)
    return bytes(out)
def delete_link_instance(ed,eid):
    """delete an RvtLinkInstance the way Revit 2024 accepts for an instance that an earlier edit ADDED: besides the element, remove its id from the Global/Latest id-lists and
    lower the ElemTable max-id trailer if it named a deleted element. Verified: single added instance and an original instance open; deleting two added instances in one save
    still fails (the partition keeps an empty gzip member), so delete added instances one per save."""
    import types
    ed.delete(eid); g=ed.g
    if getattr(g,'_ld_patched',False): return
    g._ld_patched=True
    def fin(self):
        e=self.e; dl=set(self.deleted); W=self.W; RW=self.RW; pt=self.pt; known=set(e.m.ids); rem=max(known-dl)
        def fn(raw):
            n=struct.unpack_from('<I',raw,2)[0]; rows=raw[6:]; keep=[rows[k*RW:(k+1)*RW] for k in range(n) if int.from_bytes(rows[k*RW:k*RW+W],'little') not in dl]
            out=bytearray(raw[:6]); struct.pack_into('<I',out,2,len(keep)); out+=b''.join(keep)+rows[n*RW:]
            if W==8 and struct.unpack_from('<Q',out,len(out)-12)[0] in dl: struct.pack_into('<Q',out,len(out)-12,rem)
            return bytes(out)
        e.global_edit('Global/ElemTable',fn); pt.hdr_dn=-len(dl)
        fs=[f for _,f in getattr(self,'latest_edits',[])]
        def comp(raw):
            for f in fs: raw=f(raw)
            return _latest_remove_ids(raw,dl,known)
        e.global_edit('Global/Latest',comp)
    g._finish_delete=types.MethodType(fin,g)

def empty_partition_members(path):
    """[(stream, member index)] of gzip members with 0 uncompressed bytes inside Partitions/* streams (a delete that empties the members holding added records leaves these; Revit 2024/2026 then asks to recover the file)"""
    sys.path.insert(0,os.path.expanduser('~/rvt-research/write-lab')); import cfb,rvtw
    c=cfb.CFB(open(path,'rb').read()); out=[]
    for nm,st in c.streams().items():
        if not nm.startswith('Partitions/'): continue
        P=rvtw.Stream(st.data).payload; o=P.find(rvtw.GZ); k=0
        while 0<=o<len(P):
            try: raw,end=rvtw.read_member(P,o)
            except Exception: break
            if len(raw)==0: out.append((nm,k))
            k+=1; o=end if P[end:end+3]==rvtw.GZ[:3] else P.find(rvtw.GZ,end)
    return out
