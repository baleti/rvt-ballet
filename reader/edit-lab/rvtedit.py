"""rvtedit: in-place edits of a real Revit project (2024/2026) on top of write-lab rvtgen.Gen / wledit.Editor.
    ed=Edit(src); ed.set_string(eid,old,new); ed.delete(eid,...); ed.save(dst)
Findings: Gen.locate's 'zone' heuristic also matches 21-byte tag-0x100 (L=1) byte patterns that are not records (a Wall id appears 8 times);
deleting them breaks the record chain -> zone candidates with L<2 are dropped here."""
import sys,os,re; sys.path.insert(0,os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),'write-lab'))      # was hardcoded ~/...: another checkout (remote-host) mixed write-lab versions
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import rvtgen_e as rvtgen
def _modify_span(e,eid,edits,which=0):
    """Editor.modify for records that span several gzip members (e.g. ProjectInfo, 200 KB): patch only the edited byte ranges, the length field, the Adler stamp and the
    next record's A link in place (Editor.modify rewrites the whole record inside ONE member)"""
    import struct,zlib
    pn,i,r,log,q=e.trace(eid,which); pt=e.part(pn); b=e.m.parts[pn]['joined']; W=e.m.IDW; hs=12+W
    k0,_=pt.locate(i); k1,_=pt.locate(q-1)
    if k0==k1: return e._modify_orig(eid,edits,which)
    assert not r['short'],'short record spanning members'
    rec=bytearray(b[i:q])
    for off,o,n in sorted(edits,key=lambda x:-x[0]): rec[off-i:off-i+o]=n
    pt.replace(q,4,struct.pack('<I',len(rec)-hs))
    for off,o,n in sorted(edits,key=lambda x:-x[0]): pt.replace(off,o,bytes(n))
    pt.replace(i+4+W+4,4,struct.pack('<I',len(rec)-hs)); pt.replace(i+4+W,4,struct.pack('<I',zlib.adler32(bytes(rec[4+W+8:]))&0xffffffff))
    return dict(member=k0,part=pn,spanned=True)
def _u16(t):
    """length-prefixed UTF-16LE string as Revit stores it: the prefix counts UTF-16 code UNITS (a char above U+FFFF is a surrogate pair = 2 units), not Python code points"""
    import struct as _s
    b=t.encode('utf-16le'); return _s.pack('<I',len(b)//2)+b

def _str_field(e,eid,field):
    """text of a length-prefixed UTF-16 field (first occurrence in the element's newest-partition record), read from the record bytes; None if absent"""
    import struct
    pn=e.latest_partition(eid); os.environ['PART']=pn or ''
    t=e.g.e.trace(eid); j=e.g.e.m.parts[pn or t[0]]['joined']
    for l in t[3]:
        if l[1]==field: n=struct.unpack_from('<I',j,l[2])[0]; return bytes(j[l[2]+4:l[2]+4+2*n]).decode('utf-16le','replace')
    return None
def _verify_declared(dst,ops,new_view=None,new_sheet=None,src=None,new_texts=(),new_copies=()):
    """read-back of declared edits from the OUTPUT file (the structural gate cannot see inside parameter sets): every asp:EID:NAME:VALUE must be present with exactly VALUE (UTF-16, bytes from the record, newest partition of the element). Returns problems."""
    asp=[o.split(':',3) for o in ops if o.startswith('asp:')]
    ren=[o.split(':',3) for o in ops if o.startswith(('rl:','rv:'))]
    avs=[o.split(':',2) for o in ops if o.startswith('av:')]; ass=[o.split(':',3) for o in ops if o.startswith('as:')]
    mvs={}
    for o in ops:
        if o.startswith('mv:'):
            p=o.split(':'); d=mvs.setdefault(int(p[1]),[0.0,0.0,0.0])
            for q in range(3):
                if len(p)>2+q: d[q]+=float(p[2+q])
    rots={}
    for o in ops:
        if o.startswith('rot:'):
            p=o.split(':')
            try: rots[int(p[1])]=rots.get(int(p[1]),0.0)+float(p[2])
            except (ValueError,IndexError): pass
    vds=[o.split(':') for o in ops if o.startswith('vds:')]
    crops=[o.split(':') for o in ops if o.startswith('crop:')]
    if not (asp or ren or vds or crops or new_texts or (new_copies and src) or (rots and src) or (mvs and src) or (avs and new_view and len(avs)==1) or (ass and new_sheet and len(ass)==1)): return []
    import struct; probs=[]; old=os.environ.pop('PART',None)
    try:
        e=Edit(dst)
        for _k,eid,name,val in asp:
            eid=int(eid); pid=({'Mark':-1001203,'Comments':-1010106}.get(name) or int(name))&((1<<64)-1); want='EID(%d)'%pid
            pn=e.latest_partition(eid); os.environ['PART']=pn or ''
            log=e.g.e.trace(eid)[3]; j=e.g.e.m.parts[pn or e.g.e.trace(eid)[0]]['joined']; got=None
            for k,l in enumerate(log):
                if l[1]=='ParamValueAString.m_paramId' and l[4]==want:
                    m=next((x for x in log[k+1:k+4] if x[1]=='ParamValueAString.m_value'),None)
                    if m: n=struct.unpack_from('<I',j,m[2])[0]; got=bytes(j[m[2]+4:m[2]+4+2*n]).decode('utf-16le','replace'); break
            if got!=val: probs.append('declared edit asp:%d:%s not read back exactly (got %r)'%(eid,name,None if got is None else got[:40]))
        if mvs and src:      # move read-back: FamilyInstance.m_instOrigin of the output = the source's + the summed declared offsets (instances only; other classes have no such field)
            import struct as _st
            es=Edit(src)
            def _org(ed,eid):
                pn=ed.latest_partition(eid); os.environ['PART']=pn or ''; t=ed.g.e.trace(eid); j=ed.g.e.m.parts[pn or t[0]]['joined']
                for l in t[3]:
                    if l[1]=='FamilyInstance.m_instOrigin': return _st.unpack_from('<3d',j,l[2])
                return None
            for eid,dv in mvs.items():
                o0=_org(es,eid); o1=_org(e,eid)
                if o0 is None or o1 is None: continue
                if any(abs((o1[q]-o0[q])-dv[q])>1e-9*max(1.0,abs(dv[q])) for q in range(3)): probs.append('declared edit mv:%d origin moved by %r, declared %r'%(eid,tuple(round(o1[q]-o0[q],9) for q in range(3)),tuple(dv)))
        if rots and src:      # rotation read-back: FamilyInstance.m_RefDir of the output = the source's rotated about the vertical axis by the summed declared degrees
            import struct as _st, math as _m
            es2=Edit(src)
            def _ref(ed,eid):
                pn=ed.latest_partition(eid); os.environ['PART']=pn or ''; t=ed.g.e.trace(eid); j=ed.g.e.m.parts[pn or t[0]]['joined']
                for l in t[3]:
                    if l[1]=='FamilyInstance.m_RefDir': return _st.unpack_from('<3d',j,l[2])
                return None
            for eid,deg in rots.items():
                r0=_ref(es2,eid); r1=_ref(e,eid)
                if r0 is None or r1 is None: continue
                c,sn=_m.cos(_m.radians(deg)),_m.sin(_m.radians(deg)); ex=(c*r0[0]-sn*r0[1],sn*r0[0]+c*r0[1],r0[2])
                if any(abs(r1[q]-ex[q])>1e-9 for q in range(3)): probs.append('declared edit rot:%d RefDir %r, expected %r for %g deg'%(eid,tuple(round(x,9) for x in r1),tuple(round(x,9) for x in ex),deg))
        if new_copies and src:      # copy read-back: the new element's FamilyInstance.m_instOrigin = the original's (in the source) + the declared offset; the original is untouched
            import struct as _st
            es3=Edit(src)
            def _org2(ed,eid):
                pn=ed.latest_partition(eid); os.environ['PART']=pn or ''; t=ed.g.e.trace(eid); j=ed.g.e.m.parts[pn or t[0]]['joined']
                for l in t[3]:
                    if l[1]=='FamilyInstance.m_instOrigin': return _st.unpack_from('<3d',j,l[2])
                return None
            for se,nid,off in new_copies:
                o0=_org2(es3,se); o1=_org2(e,nid)
                if o0 is None: continue
                if o1 is None: probs.append('declared edit cp:%d new element %d has no readable origin'%(se,nid)); continue
                if any(abs((o1[q]-o0[q])-off[q])>1e-9*max(1.0,abs(off[q])) for q in range(3)): probs.append('declared edit cp:%d copy %d offset %r, declared %r'%(se,nid,tuple(round(o1[q]-o0[q],9) for q in range(3)),off))
        for p_ in crops:      # crop region: Viewer BoundedSpace.m_boundOffset = (x1,x0,y1,y0,..) and Crop View active flags (bound flags 1,1,1,1)
            import struct as _st
            x0,y0,x1,y1=[float(q) for q in p_[2:6]]; act=not (len(p_)>6 and p_[6] in ('0','false','False'))
            os.environ.pop('PART',None); v=e._grp(int(p_[1]))['Viewer']
            pn=e.latest_partition(v); os.environ['PART']=pn or ''; z=e._ent(v,'BoundedSpace.m_boundOffset'); j=e.g.bj
            got=_st.unpack_from('<4d',j,z[0]); fl=_st.unpack_from('<4B',j,e._ent(v,'BoundedSpace.m_boundActive')[0])
            if any(abs(got[q]-(x1,x0,y1,y0)[q])>1e-9 for q in range(4)) or (act and fl!=(1,1,1,1)): probs.append('declared edit crop:%s offsets %r flags %r != %r active=%s'%(p_[1],tuple(round(x,9) for x in got),fl,(x1,x0,y1,y0),act))
        for p_ in vds:      # visual style: ViewDisplayModel.m_surfaces int
            want={'wire':1,'wireframe':1,'hlr':2,'shaded':3,'shadededges':4,'rendering':5}.get(p_[2].lower()) or int(p_[2]); eid=int(p_[1])
            pn=e.latest_partition(eid); os.environ['PART']=pn or ''; t=e.g.e.trace(eid); j=e.g.e.m.parts[pn or t[0]]['joined']; got=None
            for l in t[3]:
                if l[1]=='ViewDisplayModel.m_surfaces': got=struct.unpack_from('<i',j,l[2])[0]
            if got!=want: probs.append('declared edit vds:%d style %r != %r'%(eid,got,want))
        for nid,txt in new_texts:      # new text note: its RTF stream must contain the (escaped) text exactly as the writer escapes it
            pn=e.latest_partition(nid); os.environ['PART']=pn or ''; t=e.g.e.trace(nid); j=e.g.e.m.parts[pn or t[0]]['joined']; rtf=None
            for l in t[3]:
                if l[1]=='RtfData.m_arrRtfStream': rtf=bytes(j[l[2]+4:l[3]])
            esc=''.join('\\'+c if c in '\\{}' else (c if ord(c)<128 else "\\'%02x"%ord(c.encode('cp1252'))) for c in txt).encode('ascii')
            if rtf is None or esc not in rtf: probs.append('declared edit tn: new text note %d does not contain %r'%(nid,txt[:40]))
        for k_,eid,old,new in ren:
            f='DatumPlane.m_text' if k_=='rl' else 'DBView.m_viewName'; got=_str_field(e,int(eid),f)
            if got!=new: probs.append('declared edit %s:%s rename not read back exactly (got %r)'%(k_,eid,got))
        if len(avs)==1 and new_view:
            got=_str_field(e,new_view,'DBView.m_viewName')
            if got!=avs[0][2]: probs.append('declared edit av: new view %d name %r != %r'%(new_view,got,avs[0][2]))
        if len(ass)==1 and new_sheet:
            n_=_str_field(e,new_sheet,'DBViewDrafting.m_sheetNumber'); nm=_str_field(e,new_sheet,'DBView.m_viewName')
            if (n_,nm)!=(ass[0][2],ass[0][3]): probs.append('declared edit as: new sheet %d number/name %r != %r'%(new_sheet,(n_,nm),tuple(ass[0][2:4])))
    finally:
        os.environ.pop('PART',None)
        if old is not None: os.environ['PART']=old
    return probs

def _noid(x):
    """element id slot holding 'no element' (-1): 8-byte form (2024+) >= 2**62, 4-byte form (Revit 2020-2023) 0xFFFFFFFF; real ids never lie in 2**31..2**32-1 (c3x-opusyears 2026-11-22)"""
    return x >= 2**62 or 2**31 <= x < 2**32

class Edit:
    def __init__(self,src):
        self.src=src
        self.g=rvtgen.Gen(src); g=self.g; ol=g.locate
        g.e._modify_orig=g.e.modify; g.e.modify=lambda eid,edits,which=0: _modify_span(g.e,eid,edits,which)
        self.sg=None
        if os.environ.get('SRCPART'):       # templates come from another partition of the same file than the one that receives new elements
            _p=os.environ.get('PART'); os.environ['PART']=os.environ['SRCPART']
            try: self.sg=rvtgen.Gen(src)
            finally:
                if _p is None: os.environ.pop('PART',None)
                else: os.environ['PART']=_p
        def loc(tid):
            L=ol(tid); L['zone']=[(s,l) for s,l in L['zone'] if l>21+0 or l!=21]; return L
        g.locate=loc
    def _chk(self,eid):
        pn=self.g.e.trace(eid)[0]
        if pn!=self.g.pn: raise RuntimeError('element %d lives in %s but this save edits %s (multi-partition file: edit one partition per save; env PART)'%(eid,pn,self.g.pn))
    def _defer(self,eid,fn):
        """edits are applied by Gen.commit in descending offset order (offsets refer to the unmodified file), so queue instead of applying"""
        self._chk(eid); _t=self.g.e.trace(eid); i=_t[1]; self.g.edits=getattr(self.g,'edits',[])+[(_t[4]+0.5,fn)]      # keyed at the record END: an insertion (new record chain) lands 4 bytes after the record start and must run after this edit, not inside the span it rewrites
    def _rec_edit(self,eid,edits):
        """several edits of ONE record must reach Editor.modify together (each modify rewrites the whole record from the unmodified bytes)"""
        self.pending=getattr(self,'pending',{}); p=self.pending.setdefault(eid,[]); first=not p; p.extend(edits)
        if first: self._defer(eid,lambda: self._dbgmod(eid))
        if os.environ.get("EDIT_DBG"): print("REC_EDIT",eid,[(o,n,b.hex()[:40]) for o,n,b in edits])
    def _dbgmod(self,eid):
        m=self._merge_spans(self.pending[eid])
        if os.environ.get('EDIT_DBG'): print('MODIFY',eid,[(o,n,len(b),b.hex()[:24]) for o,n,b in m])
        return self.g.e.modify(eid,m)
    @staticmethod
    def _merge_spans(edits):
        """same-length edits (offset, n, bytes) from several ops (mv + rot diff the same original record) may overlap: overlay them byte by byte, later ops win, and regroup into disjoint spans; length-changing edits pass through"""
        ov={}; rest=[]
        for o,n,b in edits:
            if len(b)==n:
                for k in range(n): ov[o+k]=b[k:k+1]
            else: rest.append((o,n,b))
        out=[]; ks=sorted(ov); k=0
        while k<len(ks):
            j=k
            while j+1<len(ks) and ks[j+1]==ks[j]+1: j+=1
            out.append((ks[k],j-k+1,b''.join(ov[x] for x in ks[k:j+1]))); k=j+1
        return sorted(out+rest)
    def _str_edit(self,eid,fieldname,new,match=None):
        import struct
        log=self.g.e.trace(eid)[3]; ent=[l for l in log if l[1]==fieldname and (match is None or l[4]==match)][0]
        nb=_u16(new); self._rec_edit(eid,[(ent[2],ent[3]-ent[2],nb)])
    def set_string(self,eid,old,new): self._str_edit(eid,'ParamValueAString.m_value',new,old)
    def set_field(self,eid,field,value,fmt='<d',occ=0):
        """overwrite a fixed-size scalar field of an element record by its decoded field name (e.g. DBView.m_scale)"""
        import struct
        log=self.g.e.trace(eid)[3]; ent=[l for l in log if l[1]==field][occ]; nb=struct.pack(fmt,*value) if isinstance(value,(tuple,list)) else struct.pack(fmt,value); assert len(nb)==ent[3]-ent[2],(len(nb),ent[3]-ent[2])
        self._rec_edit(eid,[(ent[2],len(nb),nb)])
    def move_annotation(self,eid,dx,dy):
        """translate a view annotation (TextNote ...): m_orig/leader points in the record, header outline triples when present"""
        _mv=self.__dict__.setdefault('_moved_eids',set())
        if eid in _mv: raise RuntimeError('element %d was already moved/rotated in this edit session: edits of one element do not compose (each is computed from the ORIGINAL record); give the net change in one call'%eid)
        _mv.add(eid)
        import struct
        g=self.g; pn,i,r,log,q=g.e.trace(eid); T=g.template(eid); edits=[]; BJ=g.e.m.parts[pn]['joined']      # trace offsets index the element's own partition; g.bj is the PART/first partition only (c7x-rvtmove)
        for l in log:
            if l[1] in ('TextElement.m_orig','Leader.m_end','Leader.m_elbow','Leader.m_anchor','TagOrientationCell.m_headLocation') and l[3]-l[2]==24:
                x,y,z=struct.unpack_from('<3d',BJ,l[2]); edits.append((l[2],24,struct.pack('<3d',x+dx,y+dy,z)))
        if not edits: raise NotImplementedError('no annotation origin fields in %s'%r['class'])
        self._rec_edit(eid,edits)
        hl={n:(o,e) for n,o,e,_ in T['hlog']}
        if 'Outline.m_minmax' in hl:
            o=hl['Outline.m_minmax'][0]; hdr=bytearray(T['hdr']); b=struct.unpack_from('<6d',hdr,o); struct.pack_into('<6d',hdr,o,b[0]+dx,b[1]+dy,b[2],b[3]+dx,b[4]+dy,b[5])
            g.replace_existing(eid,hdr=bytes(hdr))
        return len(edits)
    def move_dim_line(self,eid,dx,dy):
        """slide a dimension's line/text origin by (dx,dy) (references and the measured value are unchanged): DimSegInfo.m_origin + Dimension.m_oldOrigin"""
        _mv=self.__dict__.setdefault('_moved_eids',set())
        if eid in _mv: raise RuntimeError('element %d was already moved/rotated in this edit session: edits of one element do not compose (each is computed from the ORIGINAL record); give the net change in one call'%eid)
        _mv.add(eid)
        import struct
        g=self.g; _t=g.e.trace(eid); log=_t[3]; ed=[]; BJ=g.e.m.parts[_t[0]]['joined']
        for l in log:
            if l[1] in ('DimSegInfo.m_origin','Dimension.m_oldOrigin','GLine.m_origin') and l[3]-l[2]==24:
                x,y,z=struct.unpack_from('<3d',BJ,l[2]); ed.append((l[2],24,struct.pack('<3d',x+dx,y+dy,z)))
        for l in log:
            if l[1]=='Dimension.m_refPnts' and l[3]-l[2]>=28:       # u32 count, then points; the first one carries the dimension line position (learnt from a Revit MoveElement pair)
                x,y,z=struct.unpack_from('<3d',BJ,l[2]+4); ed.append((l[2]+4,24,struct.pack('<3d',x+dx,y+dy,z)))
        assert ed,'not a dimension'; self._rec_edit(eid,ed); return len(ed)
    def add_string_param(self,eid,pid,text):
        """add a string parameter value (signed pid, e.g. -1010106 Comments) to an element that already owns a string parameter set; entries are sorted by signed id"""
        import struct
        g=self.g; log=g.e.trace(eid)[3]; sets=[l for l in log if l[1]=='ParamValueSetAString.m_paramSet']
        if not sets: return self._new_string_set(eid,pid,text)
        st=sets[0]; b=g.bj; cnt=struct.unpack_from('<I',b,st[2])[0]; p=st[2]+4; ent=[]; W=g.W; PF='<i' if W==4 else '<q'      # parameter ids are ElementIds: 4 bytes before 2024
        for _ in range(cnt):
            pid_=struct.unpack_from(PF,b,p)[0]; n=struct.unpack_from('<I',b,p+W)[0]; ent.append((pid_,p)); p+=W+4+2*n
        assert p==st[3],'string set entries do not end at the set end (layout differs)'
        if any(x[0]==pid for x in ent): raise KeyError('param already present; use set_string')
        pos=next((x[1] for x in ent if x[0]>pid),p)
        nb=struct.pack(PF,pid)+_u16(text)
        self._rec_edit(eid,[(pos,0,nb),(st[2],4,struct.pack('<I',cnt+1))])
    def _new_string_set(self,eid,pid,text):
        """element without a string parameter set: its null pointer (4 bytes) becomes a new-object marker (ffffffff + class id taken from any element that owns a set) and the
        set body (count + entries) is inserted where the bodies of the later pointers (ElementId set, geometry steps, GeomTable) begin"""
        import struct
        g=self.g; t=g.e.trace(eid); log=t[3]; b=g.bj
        ptr=[l for l in log if l[1]=='Element.m_pParamValueSetAString'][0]; assert ptr[3]-ptr[2]==4,'pointer is not null'
        if not hasattr(self,'_setmark'):
            self._setmark=None
            for i in [576456]+sorted(g.e.m.ids)[::-1][:20000]+sorted(g.e.m.ids)[:20000]:      # newest elements first: the lowest ids (types, datums) rarely own a set
                try: tt=g.e.trace(i); ll=[l for l in tt[3] if l[1]=='Element.m_pParamValueSetAString']
                except Exception: continue
                if ll and ll[0][3]-ll[0][2]==6: self._setmark=bytes(g.e.m.parts[tt[0]]['joined'][ll[0][2]:ll[0][3]]); break
        assert self._setmark,'no element with a string set to learn the class marker from'
        later=[l[2] for l in log if l[1].startswith(('ParamValueSetElementId','ParamValueElementId','GeomStepList','GeomTable')) and l[2]>ptr[2]]
        assert later,'cannot find the body area'; pos=min(later)
        self._newsets=getattr(self,'_newsets',{}); ent=self._newsets.setdefault(eid,{})
        if pid in ent: raise KeyError('param already added in this save')
        ent[pid]=text; body=lambda: struct.pack('<I',len(ent))+b''.join(struct.pack('<i' if g.W==4 else '<q',p)+_u16(t) for p,t in sorted(ent.items()))
        if len(ent)==1: self._rec_edit(eid,[(ptr[2],4,self._setmark),(pos,0,body())]); self._newset_idx=getattr(self,'_newset_idx',{}); self._newset_idx[eid]=(len(self.pending[eid])-1,pos)
        else: k,pos=self._newset_idx[eid]; self.pending[eid][k]=(pos,0,body())
    def hide_in_view(self,view,*ids):
        """Hide in View: ids appended to DBView.m_explicitlyHiddenElements (count + 8-byte ids)"""
        import struct
        b=self.g.bj; ent=[l for l in self.g.e.trace(view)[3] if l[1]=='HiddenElementsViewSettings.m_hiddenElements'][0]; n=struct.unpack_from('<I',b,ent[2])[0]
        have=[struct.unpack_from('<Q',b,ent[2]+4+8*k)[0] for k in range(n)]; new=[i for i in ids if i not in have]
        self._rec_edit(view,[(ent[3],0,b''.join(struct.pack('<Q',i) for i in new)),(ent[2],4,struct.pack('<I',n+len(new)))])
    OVR_OGS=bytes.fromhex('00000000000101010100000000000000000000000000000000ffffffff6b0800000000000000000000000000000000000000000000000000000000000000000000000000000000')
    def hide_categories(self,view,*cats):
        """Visibility/Graphics: category unchecked = id in the view's IckyExcludedCategoriesSetPtrWrapper.m_categoryIds (count + ascending unsigned 8-byte ids; BuiltInCategory values are negative)"""
        import struct
        b=self.g.bj; ent=[l for l in self.g.e.trace(view)[3] if l[1]=='IckyExcludedCategoriesSetPtrWrapper.m_categoryIds'][0]; n=struct.unpack_from('<I',b,ent[2])[0]
        ids=sorted(set([struct.unpack_from('<Q',b,ent[2]+4+8*k)[0] for k in range(n)]+[c&((1<<64)-1) for c in cats]))
        self._rec_edit(view,[(ent[2],ent[3]-ent[2],struct.pack('<I',len(ids))+b''.join(struct.pack('<Q',i) for i in ids))])
    def category_override(self,view,cat,rgb=None,lw=None,cut=False):
        """V/G category override (projection, or cut with cut=True): entry (category id, GStyle) in GraphicOverrides.m_gStylesProj/Cut; GStyle = line pattern id, material id (both -1 = none),
        pen number (0xffffffff = none), colour 0x00BBGGRR (0x01000000 = none), screen-sized flag. Structure from a Revit SetCategoryOverrides re-save diff"""
        import struct
        b=self.g.bj; nm='GraphicOverrides.m_gStyles'+('Cut' if cut else 'Proj'); ent=[l for l in self.g.e.trace(view)[3] if l[1]==nm][0]; n=struct.unpack_from('<I',b,ent[2])[0]
        assert ent[3]-ent[2]==4+33*n,'unexpected entry size'
        cid=cat&((1<<64)-1); col=(rgb[0]|rgb[1]<<8|rgb[2]<<16) if rgb else 0x01000000
        e=struct.pack('<QQQIIB',cid,(1<<64)-1,(1<<64)-1,lw if lw is not None else 0xffffffff,col,0)
        es=[(struct.unpack_from('<Q',b,ent[2]+4+33*k)[0],bytes(b[ent[2]+4+33*k:ent[2]+4+33*(k+1)])) for k in range(n) if struct.unpack_from('<Q',b,ent[2]+4+33*k)[0]!=cid]+[(cid,e)]
        self._cat=getattr(self,'_cat',{}); key=(view,nm)
        if key in self._cat: es=[x for x in self._cat[key] if x[0]!=cid]+[(cid,e)]       # several catovr on one list in one save: rewrite the pending edit
        es.sort(); self._cat[key]=es; ed=(ent[2],ent[3]-ent[2],struct.pack('<I',len(es))+b''.join(x[1] for x in es))
        if key in getattr(self,'_cat_at',{}): self.pending[view][self._cat_at[key]]=ed
        else: self._rec_edit(view,[ed]); self._cat_at=getattr(self,'_cat_at',{}); self._cat_at[key]=len(self.pending[view])-1
    OVR_FK={2024:(0x0845,0x0844),2026:(0x08a4,0x08a3)}       # GFillPatternOverrider / GFillColorOverrider class ids
    OVR_MK={2024:(0x0857,0x0870),2026:(0x08b6,0x08ce)}       # class ids of GPenNumberOverrider / GSurfacesTransparencyOverrider (from Revit re-saves)
    def override_in_view(self,view,ids,rgb=None,ht=False,lw=None,tr=None,fp=None,fc=None,clw=None,cc=None,cfp=None,cfc=None):
        """per-element graphic override in a view (projection line colour rgb, halftone, projection line weight lw (pen number), surface transparency tr 0-100): fills the view's EMPTY
        AdHocOverrides (map id->settings index 0, one AdHocGraphicSettings -> OverrideGraphicSettings -> overrider objects); the object bodies are inserted where Revit puts them
        (before the first filter settings / override settings / overrider body). Structure learnt by diffing Revit SetElementOverrides re-saves (2024, 2026); AdHocGraphicSettings
        and overrider class ids per year, the OverrideGraphicSettings / pen colour markers come from the view's own filter objects"""
        import struct
        if rgb=='ht': rgb,ht=None,True
        g=self.g; b=g.bj; L=g.e.trace(view)[3]
        by=lambda n:[l for l in L if l[1]==n]
        em,os_=by('AdHocOverrides.m_elementMap')[0],by('AdHocOverrides.m_oaSettings')[0]
        nmap=struct.unpack_from('<I',b,em[2])[0]; nset=struct.unpack_from('<I',b,os_[2])[0]; assert (nmap==0)==(nset==0)
        fgs=by('FilterGraphicSettings.m_filterElemId'); ogs=by('OverrideGraphicSettings.m_detailLevel'); col=by('GStyleColorOverrider.m_color')
        assert fgs and ogs and col,'view has no filter/override objects to anchor the new bodies'
        pm=[l for l in L if l[1] in ('AdHocGraphicSettings.m_pOverrideGraphicSettings','FilterGraphicSettings.m_pOverrideGraphicSettings')]
        ogs_mark=bytes(b[pm[0][2]:pm[0][2]+6]); assert ogs_mark[:4]==b'\xff'*4
        pen=[l for l in L if l[1]=='OverrideGraphicSettings.m_oProjPenColor' and l[3]-l[2]==6][0]; pen_mark=bytes(b[pen[2]:pen[3]])
        yr=2026 if os.environ.get('YEAR')=='2026' else 2024; pn_c,tr_c=self.OVR_MK[yr]; ff=b'\xff'*4
        null=b'\0'*4; f=[null]*15; bod={}
        mk=lambda c: ff+struct.pack('<H',c)
        def put(i,marker,body): f[i]=marker; bod[i]=body
        if lw is not None: put(0,mk(pn_c),struct.pack('<I',lw))
        if clw is not None: put(1,mk(pn_c),struct.pack('<I',clw))
        if rgb is not None: put(4,pen_mark,struct.pack('<I',rgb[0]|rgb[1]<<8|rgb[2]<<16))
        if cc is not None: put(5,pen_mark,struct.pack('<I',cc[0]|cc[1]<<8|cc[2]<<16))
        if fp is not None: put(6,mk(self.OVR_FK[yr][0]),struct.pack('<QB',fp,1))       # foreground surface pattern id
        if cfp is not None: put(8,mk(self.OVR_FK[yr][0]),struct.pack('<QB',cfp,1))
        if fc is not None: put(10,mk(self.OVR_FK[yr][1]),struct.pack('<IB',fc[0]|fc[1]<<8|fc[2]<<16,1))
        if cfc is not None: put(12,mk(self.OVR_FK[yr][1]),struct.pack('<IB',cfc[0]|cfc[1]<<8|cfc[2]<<16,1))
        if tr is not None: put(14,mk(tr_c),struct.pack('<I',tr))
        bodies=b''.join(bod[i] for i in sorted(bod))
        ogsb=struct.pack('<IBBBBB',0,1 if ht else 0,1,1,1,1)+b''.join(f)
        if nset==0:
            lists=struct.pack('<I',len(ids))+b''.join(struct.pack('<QI',x,0) for x in ids)+struct.pack('<I',1)+ff+struct.pack('<H',self._adhoc_cls(L,b))
            ed_=[(em[2],os_[3]-em[2],lists),(fgs[0][2],0,ogs_mark+struct.pack('<I',1)),(ogs[0][2],0,ogsb),(col[0][2],0,bodies)]
        else:
            # APPEND (structure from a Revit second SetElementOverrides on a view that already has one): map re-sorted by element id, new settings index = old count,
            # new AdHocGraphicSettings / OverrideGraphicSettings / overrider bodies go after the view's existing ad-hoc ones (before the filter objects)
            ents=[(struct.unpack_from('<QI',b,em[2]+4+12*k)) for k in range(nmap)]; assert os_[3]-os_[2]==4+6*nset
            ents=sorted([e for e in ents if e[0] not in ids]+[(x,nset) for x in ids])
            mlist=struct.pack('<I',nset+1)+bytes(b[os_[2]+4:os_[3]])+ff+struct.pack('<H',self._adhoc_cls(L,b))
            allogs=[k for k,l in enumerate(L) if l[1]=='OverrideGraphicSettings.m_detailLevel']
            assert len(allogs)>nset,'no filter override object after the existing ad-hoc ones'
            first_f=L[allogs[nset]][2]
            size={pn_c:4,tr_c:4,self.OVR_FK[yr][0]:9,self.OVR_FK[yr][1]:5,struct.unpack('<H',pen_mark[4:6])[0]:4}; used=0
            for k in allogs[:nset]:
                for l in L[k:k+21]:
                    if l[1].startswith('OverrideGraphicSettings.m_o') and l[3]-l[2]==6:
                        c=struct.unpack('<H',bytes(b[l[2]+4:l[3]]))[0]; assert c in size,'unknown overrider class %x'%c; used+=size[c]
            names=('GPenNumberOverrider.m_penNumber','GStyleColorOverrider.m_color','GSurfacesTransparencyOverrider.m_transparency','GFillColorOverrider.m_color','GFillPatternOverrider.m_fillPatternId')
            b0=min(l[2] for l in L if l[1] in names)
            ed_=[(em[2],4+12*nmap,struct.pack('<I',len(ents))+b''.join(struct.pack('<QI',*e) for e in ents)),(os_[2],os_[3]-os_[2],mlist),
                 (fgs[0][2],0,ogs_mark+struct.pack('<I',1)),(first_f,0,ogsb),(b0+used,0,bodies)]
        self._rec_edit(view,ed_)
    def _adhoc_cls(self,L,b):
        """class id of AdHocGraphicSettings = id used by the first non-empty AdHocOverrides.m_oaSettings of any view (2024: 133)"""
        if not hasattr(self,'_ahc'):
            self._ahc=int(os.environ.get('ADHOC_CLS','138' if os.environ.get('YEAR')=='2026' else '133'))
        return self._ahc
    def rename_level(self,eid,old,new): self._str_edit(eid,'DatumPlane.m_text',new,old)
    def rename_type(self,eid,old,new): self._str_edit(eid,'SymbolInfo.m_name',new,old or None)      # empty old: the type's own name
    def set_type_param(self,eid,pid,value):
        """overwrite the double value of the NamedParam with paramId pid (positive id, e.g. 134304) of a type element"""
        import struct
        log=self.g.e.trace(eid)[3]; want='EID(%d)'%pid
        for k,l in enumerate(log):
            if l[1]=='NamedParam.m_paramId' and l[4]==want:
                vl=next(log[j] for j in range(k-1,max(k-12,-1),-1) if log[j][1]=='NamedParam.m_value'); nb=struct.pack('<d',value); assert len(nb)==vl[3]-vl[2]
                self._rec_edit(eid,[(vl[2],len(nb),nb)]); return
        raise KeyError('no NamedParam with paramId %d'%pid)
    def rename_view(self,eid,old,new): self._str_edit(eid,'DBView.m_viewName',new,old)
    def set_num(self,eid,pid,value,kind='Double'):
        """overwrite an EXISTING stored Double/Int parameter value (signed parameter id pid) in the element's own parameter set"""
        import struct
        if kind=='Double' and os.environ.get('RVTEDIT_SETNUM_GEOM')!='1' and (lambda c: not c.endswith(('Type','Attributes','Attr','Sym')) and any(k in c for k in ('Wall','Floor','Roof','Ceiling','Sweep')))(self.g.e.trace(eid)[2]['class'] or ''):      # c4x-rvtdiff 2026-11-15: Revit-made wall height change regenerates Envelope/GNode/FaceHist (witness wiso2); a bare parameter write saved a wall whose height param said 15 and geometry said 12
            raise NotImplementedError('numeric parameter %d of wall/floor %d refused: its dimensions/offsets drive stored geometry (floor offset: Floor.m_bottom/m_top and 5 Plane.m_origin shift with it, witness floor_off) that Revit regenerates (RVTEDIT_SETNUM_GEOM=1 to force)'%(pid,eid))
        log=self.g.e.trace(eid)[3]; want='EID(%d)'%(pid & ((1<<64)-1))
        for k,l in enumerate(log):
            if l[1]=='ParamValue%s.m_paramId'%kind and l[4]==want:
                vn='ParamValue%s.m_value'%kind; vl=next((log[j] for j in range(k-1,max(k-8,-1),-1) if log[j][1]==vn),None) or next(log[j] for j in range(k+1,k+8) if log[j][1]==vn)
                nb=struct.pack('<d' if kind=='Double' else '<i',value); assert len(nb)==vl[3]-vl[2]
                self._rec_edit(eid,[(vl[2],vl[3]-vl[2],nb)]); return
        raise KeyError('param %d (%s) not stored on %d'%(pid,kind,eid))
    def joined_walls(self,eid):
        """walls named inside the join fields (Join*/EndInfo*) of wall eid's record; [] for non-walls"""
        e=self.g.e; pn,i,r,log,q=e.trace(eid)
        if r.get('class')!='SWall': return []
        W=self.g.W; j=e.m.parts[pn]['joined']; out=set(); _ids=set(e.m.ids)
        for l in log:
            if 'Join' not in l[1] and 'EndInfo' not in l[1]: continue
            for k in range(l[2],l[3]-W+1):
                v=int.from_bytes(bytes(j[k:k+W]),'little')
                if v!=eid and v not in out and v in _ids:
                    try:
                        if e.trace(v)[2].get('class')=='SWall': out.add(v)
                    except Exception: pass
        return sorted(out)
    def dependents(self,eid):
        """elements whose header deletion list names eid (they die with it): raw search of the id in the header region, then a decode of the owning headers"""
        import struct,re,bisect
        g=self._tgen(eid); W=g.W; bj=g.bj; EHT=g.EHT; starts=[]; q=0
        while bj[q+W+4:q+W+6]==EHT:
            starts.append(q); q+=W+4+struct.unpack_from('<I',bj,q+W)[0]+4
        hend=q; idb=eid.to_bytes(self.g.W,'little'); owners=set(); k=-1
        while True:
            k=bj.find(idb,k+1)
            if k<0 or k>=hend: break
            owners.add(starts[bisect.bisect_right(starts,k)-1])
        out=[]
        for hk in sorted(owners):
            oid=int.from_bytes(bj[hk:hk+W],'little')
            if oid==eid: continue
            g.e.m.dec.log=[]; g.e.m.dec.trace=True; g.e.m.dec.record(bj,hk-4,True)
            for l in g.e.m.dec.log:      # c1x-opusmoves 2026-11-23: test the list BYTES (u32 count + W-byte ids); the logged value is cut at 60 chars (rvt_decode.py), so 'EID(n)' in str() missed ids past the 5th/6th entry (2026 template view 4664: level 5855 is 10th)
                if l[1]=='ElementParents.m_deletion':
                    o,e=l[2],l[3]; c=struct.unpack_from('<I',bj,o)[0] if e-o>=4 else -1
                    if e-o==4+c*W: hit=idb in {bytes(bj[o+4+j*W:o+4+(j+1)*W]) for j in range(c)}
                    else: hit=('EID(%d)'%eid) in str(l[4])      # not a plain id list: old test
                    if hit: out.append(oid)
        return sorted(set(out))
    def cascade(self,eid,seen=None):
        """eid plus everything that dies with it (transitively)"""
        seen=seen if seen is not None else []
        if eid in seen: return seen
        seen.append(eid)
        for d in self.dependents(eid): self.cascade(d,seen)
        return seen
    def delete(self,*ids):
        for i in ids: self._chk(i); self.g.delete(i)
    def owned_set(self,eid):
        """what Revit's Delete removes with eid (learnt against Delete sets of Structural 2024): direct header-list dependents that cannot survive: hosted FamilyInstances (InsertableInst.m_hostId),
        tags whose only target is eid, dimensions/spot elevations/alignments left with fewer than 2 distinct references; joins, neighbours, floors and walls that merely list eid stay."""
        import struct
        g=self.g; e=g.e; idb=eid.to_bytes(self.g.W,'little'); out={eid}
        for y in self.dependents(eid):
            pn,i,r,log,q=e.trace(y); c=r['class']; refs=lambda name: {bytes(g.bj[l[2]:l[2]+8]) for l in log if l[1] in name}
            if c.startswith('Rbs') and c.endswith('System'): raise RuntimeError('REFUSED: element %d is a member of %s %d (circuit/system); deleting it leaves an empty system that Revit removes at load (c7x item 219, Revit 2025 warning); delete the system membership in Revit first'%(eid,c,y))
            if c=='FamilyInstance':
                if any(l[1]=='InsertableInst.m_hostId' and bytes(g.bj[l[2]:l[2]+8])==idb for l in log): out.add(y)
            elif c in ('IndependentTag','SpotElevation','AnnotationSymbol'):
                t=refs(('RoomBoundingItem.m_linkInstOrHostId',))-{b'\xff'*8}
                if t<={idb}: out.add(y)
            elif c in ('LinearDimString','AngularDim','Dimension'):
                t=[bytes(g.bj[l[2]:l[2]+8]) for l in log if l[1]=='GeomRef.m_elemId']       # entries, not distinct ids: a dimension to a grid and 2 refs of one link instance survives
                if len([x for x in t if x!=idb and x!=b'\xff'*8])<2: out.add(y)
            elif c=='Alignment': out.add(y)
        try:      # c7x item 222: Revit removes an IndependentTag whose only target is eid, but the tag is NOT in eid's header deletion list (2025 Electrical: tag 1569437 / instance 1403669), so dependents() never finds it; scan the tag records
            import re as _re, rvt_xcache as _xc
            _x=_xc.get_x_ro(self.src); _nn=b'\xff'*8
            def _fnd(o,res):
                if isinstance(o,dict):
                    for k_,v_ in o.items():
                        if k_=='m_linkInstOrHostId': res.append(v_)
                        else: _fnd(v_,res)
                elif isinstance(o,list):
                    for v_ in o: _fnd(v_,res)
            for (te,tc),tr in _x['recs'].items():
                if tc!='IndependentTag': continue
                _r=[]; _fnd(tr.get('fields'),_r)
                _t={int(m_) for v_ in _r for m_ in _re.findall(r'\d+',str(v_)) if not _noid(int(m_))}
                if eid in _t and _t<={eid}: out.add(te)
        except Exception as _ex: raise RuntimeError('REFUSED: cannot check tags of %d (%s)'%(eid,_ex))
        return sorted(out)
    def delete_floor(self,fid):
        """delete a floor with what it owns: its VarSketch (named in its deletion list), the sketch curves/plane that die with the sketch, span-direction symbols with their instances,
        regen splitters and the floor's direct dependents. Verified against Revit's Delete set (15 ids for Structural floor 621720)."""
        import re
        g=self.g; e=g.e; T=g.template(fid); cl=lambda x: e.trace(x)[2]['class']; SK=('VarSketch','CurveElem','SketchPlane'); out={fid}
        for n,o,en,v in T['hlog']:
            if n=='ElementParents.m_deletion':
                out|={int(x) for x in self._idl(T['hdr'],o,en,v) if int(x)<2**40 and int(x)!=fid and cl(int(x)) in SK}
        out|=set(self.dependents(fid)); todo=[x for x in out if cl(x) in SK or cl(x)=='SpanDirectionSymbol']
        while todo:
            n=todo.pop()
            for y in self.dependents(n):
                if y not in out and (cl(y) in SK+('Floor',) or (cl(n)=='SpanDirectionSymbol' and cl(y)=='FamilyInstance')): out.add(y); todo.append(y)
        ids=sorted(out); self.delete(*ids); return ids
    def delete_view(self,vid):
        """delete a view that is not on a sheet with everything that dies with it (view group, view-owned dims/tags); view sheet sets keep existing"""
        ids=[i for i in self.cascade(vid) if self.g.e.trace(i)[2]['class']!='ViewSheetSet']; self.delete(*ids); return ids
    def delete_sheet(self,sid):
        """delete a sheet with its viewports/titleblock/sheet schedules (cascade) and un-place the views that were on it. 2024: a sheet schedule's ViewSchedule is not in the cascade and stays as an orphan view"""
        import re
        ids=self.cascade(sid); un=[]
        for i in ids:
            t=self.g.e.trace(i)
            if t[2]['class']=='Viewport':
                m=[l for l in t[3] if l[1]=='Viewport.m_dbViewId']; v=int(re.search(r'\d+',str(m[0][4])).group(0))
                if v not in ids and v<2**40 and any(l[1]=='DBView.m_sheetViewportElemId' for l in self.g.e.trace(v)[3]): un.append(v)
        self.delete(*ids)
        for v in un: self.set_field(v,'DBView.m_sheetViewportElemId',b'\xff'*8,'8s')
        return ids,un
    @staticmethod
    def _category(T):
        """signed BuiltInCategory id of the element (ElementHeader.m_categroryId), None if absent"""
        import re
        for n,o,e,v in T['hlog']:
            if n=='ElementHeader.m_categroryId':
                m=re.search(r'(\d+)',str(v))
                if m:
                    x=int(m.group(1)); return x-(1<<64) if x>=(1<<63) else x
        return None
    def _nested_children(self,T,eid):
        """child ids in FamilyInstance.m_subInstTable of the template record T of FamilyInstance eid: [u32 count][(u64 id, i32)*count]
        (the decoded log value is truncated at 60 characters, so read the record bytes); nested sub-components that Revit moves/rotates together with it"""
        import struct
        W=self.g.W; out=[]
        for n,o,e,v in T['log']:
            if n=='FamilyInstance.m_subInstTable':
                b=T['rec'][o:e]
                if len(b)>=4:
                    cnt=struct.unpack_from('<I',b,0)[0]; st=W+4
                    out=[int.from_bytes(b[4+k*st:4+k*st+W],'little') for k in range(cnt) if 4+k*st+W<=len(b)]
        return [x for x in out if 0<x and not _noid(x)]
    @staticmethod
    def _category(T):
        """signed BuiltInCategory id of the element (ElementHeader.m_categroryId), None if absent"""
        import re
        for n,o,e,v in T['hlog']:
            if n=='ElementHeader.m_categroryId':
                m=re.search(r'(\d+)',str(v))
                if m:
                    x=int(m.group(1)); return x-(1<<64) if x>=(1<<63) else x
        return None
    def _generated_owner(self,T,eid):
        """(class,id) of the element that owns this FamilyInstance as a generated/nested part: FamilyInstance.m_superInstanceId (nested sub-component of a parent
        instance; Revit-made move of 301619 moved its parent window and 3 siblings) or FamilyInstance.m_ownerElemId (railing balusters), else None.
        A header id list (joins, chains) is NOT ownership: joined beams/columns move alone in Revit (verified)."""
        g=self.g; log=g.e.trace(eid)[3]
        for fld in ('FamilyInstance.m_superInstanceId','FamilyInstance.m_ownerElemId'):
            for l in log:
                if l[1]==fld:
                    m=re.search(r'EID\((\d+)\)',str(l[4])); o=int(m.group(1)) if m else None
                    if o is not None and not _noid(o) and o!=eid:
                        try: return g.e.trace(o)[2]['class'],o
                        except Exception: return 'FamilyInstance',o
        return None
    def _wall_host_dir(self,T):
        """GLine.m_dirVec of the straight wall hosting template T (InsertableInst.m_hostId), else None"""
        import re,ast
        _h=[v for n,o,e,v in T['log'] if n=='InsertableInst.m_hostId']
        m=re.search(r'(\d+)',str(_h[0])) if _h else None
        if not m or int(m.group(1))<=0: return None
        try: _d=[l[4] for l in self.g.e.trace(int(m.group(1)))[3] if l[1]=='GLine.m_dirVec']
        except Exception: return None
        return (ast.literal_eval(_d[0]) if isinstance(_d[0],str) else _d[0]) if _d else None
    def _shifted(self,T,dx,dy,dz):
        """(hdr,rec,item) of template T translated by (dx,dy,dz): every (x,y,z) double triple inside the cached outline shifts (header, zone item), the
        record's origin fields (FamilyInstance.m_instOrigin, Trf.m_or) shift, the spatial pick key is recomputed. Learnt from a Revit MoveElement save."""
        import struct,genlib
        hl={n:(o,e) for n,o,e,_ in T['hlog']}; bb=struct.unpack_from('<6d',T['hdr'],hl['Outline.m_minmax'][0]) if 'Outline.m_minmax' in hl else None; eps=1e-6
        if T['cls']=='SWall' and bb is not None: eps=float(os.environ.get('WALL_MARGIN','2'))       # wall solids carry vertices slightly outside the outline (reveals / sweeps); unit vectors are excluded below
        anchors=None
        if os.environ.get('MV_ALLPTS')=='1' and T['cls']=='FamilyInstance': eps=float(os.environ.get('MV_MARGIN','1e-6'))      # experiment: cached solids of framing members extend past the header outline
        if T['cls']=='FamilyInstance' and bb is not None and os.environ.get('MV_ALLPTS')!='1':      # Revit's own MoveElement shifts only the instance origin and the cached outline corners of the zone item (gt: b0623 inst 314315); anything else that merely looks like a point is data
            Lr={n:(o,e) for n,o,e,_ in T['log']}; anchors=[tuple(bb[0::3][:0]) ]
            anchors=[(x,y,z) for x in (bb[0],bb[3]) for y in (bb[1],bb[4]) for z in (bb[2],bb[5])]
            if 'FamilyInstance.m_instOrigin' in Lr: anchors.append(struct.unpack_from('<3d',T['rec'],Lr['FamilyInstance.m_instOrigin'][0]))
            if 'Trf.m_or' in Lr and Lr['Trf.m_or'][1]-Lr['Trf.m_or'][0]==24: anchors.append(struct.unpack_from('<3d',T['rec'],Lr['Trf.m_or'][0]))      # c1x-rvtdiff 2026-11-16: hosted instances keep m_instOrigin at the OLD point after a first move (only Trf.m_or follows), so a second move missed the cached origin triple in the zone item (door 301609 +0.5/-0.5 left 18.5)
            _it=T['item']      # c1x-rvtmove 2026-11-22: after a rotate the header outline is a grown box while the item keeps its own (min,max) pair twice ([min][max][min][max], 48 bytes apart); the header-derived anchors then missed the item max corner and a following move left it stale (Structural 2025 606331 move,rot,rot-,move-: bbox +1 ft). Add the item's own box corners as anchors
            for _o in range(self.g.W+8,min(len(_it)-96,400)):
                _a=struct.unpack_from('<6d',_it,_o)
                if _a==struct.unpack_from('<6d',_it,_o+48) and all(w==w for w in _a) and all(_a[k]<=_a[k+3] for k in range(3)) and _a[:3]!=_a[3:] and abs(_a[0])+abs(_a[1])+abs(_a[2])>0 and bb[0]-5<=_a[0] and _a[3]<=bb[3]+5: anchors.append(_a[:3]); anchors.append(_a[3:])
        _tiny=1e-200 if (T['cls']=='FamilyInstance' and os.environ.get('RVTEDIT_MOVE_TINY')!='0') else 1e-9      # c4x-rvtdiff 2026-11-15: door 301609 outline corners carry z=-8.9e-16; the 1e-9 filter skipped those triples and left zone-item corners stale (16.3333 vs Revit 16.8333); denormals from small integers (~1e-312) stay excluded
        def shift(buf):
            b=bytearray(buf); o=self.g.W+8; n=0      # never touch the leading [id][stamp][length] words (small integers there decode as denormal doubles inside the box)
            if bb is None: return b,0      # no cached outline (annotation-like): only the record's origin fields move
            while o<=len(b)-24:
                x,y,z=struct.unpack_from('<3d',b,o)
                if x==x and y==y and z==z and all(w==0.0 or abs(w)>_tiny for w in (x,y,z)) and ((bb[0]-eps<=x<=bb[3]+eps and bb[1]-eps<=y<=bb[4]+eps and bb[2]-eps<=z<=bb[5]+eps) or (anchors is not None and any(x==a and y==b_ and z==c and (a or b_ or c) for a,b_,c in anchors))) and abs(x)+abs(y)+abs(z)>0 and not abs(x*x+y*y+z*z-1)<1e-9 and (anchors is None or any(abs(x-a)<1e-7 and abs(y-b_)<1e-7 and abs(z-c)<1e-7 for a,b_,c in anchors)):      # unit vectors (identity-matrix rows in Trf copies) are directions, never points: Revit's own MoveElement leaves them alone
                    struct.pack_into('<3d',b,o,x+dx,y+dy,z+dz); o+=24; n+=1
                else: o+=1
            return b,n
        hdr,nh=shift(T['hdr']); item,ni=shift(T['item'])
        if bb is not None and os.environ.get('RVTEDIT_MOVE_MINMAX')!='0':      # c4x-rvtdiff 2026-11-15: the min corner of Outline.m_minmax can carry a ~1e-16 coordinate (door 301609: z=-8.9e-16) that the heuristic above treats as noise, leaving the header's box min x stale (16.3333 while Revit's own move gives 16.8333); shift both corner triples explicitly when the heuristic left them alone
            _ho=hl['Outline.m_minmax'][0]; hdr=bytearray(hdr)
            for k in (0,3):
                if struct.unpack_from('<3d',hdr,_ho+8*k)==struct.unpack_from('<3d',T['hdr'],_ho+8*k):
                    _x,_y,_z=struct.unpack_from('<3d',T['hdr'],_ho+8*k); struct.pack_into('<3d',hdr,_ho+8*k,_x+dx,_y+dy,_z+dz); nh+=1
            hdr=bytes(hdr)
        rec=bytearray(T['rec']); nr=0
        _io=[struct.unpack_from('<3d',T['rec'],o) for n,o,e,v in T['log'] if n=='FamilyInstance.m_instOrigin' and e-o==24]; _tr=[struct.unpack_from('<3d',T['rec'],o) for n,o,e,v in T['log'] if n=='Trf.m_or' and e-o==24]
        _hw=self._wall_host_dir(T)      # c4x-rvtdiff 2026-11-15: Revit-made door move (house3 301609) leaves FamilyInstance.m_instOrigin at 18.0 while Trf.m_or goes 18.0 -> 18.5; the two were EQUAL before (host wall starts at the origin) so the 'differs' test below misses it: any instance hosted on a straight wall keeps m_instOrigin
        _hosted=bool(_io and _tr and max(abs(a-b) for a,b in zip(_io[0],_tr[0]))>1e-6) and os.environ.get('RVTEDIT_MOVE_INSTORIGIN')!='1' or (_hw is not None and os.environ.get('RVTEDIT_MOVE_INSTORIGIN')!='1')      # c4x-rvtdiff 2026-11-15: hosted instances (windows/doors) store m_instOrigin=(0,0,0) (host-relative) while Trf.m_or is the world position; adding the world delta to m_instOrigin made the two fields disagree. Move Trf.m_or only
        _hv=[v for n,o,e,v in T['log'] if n=='InsertableInst.m_hostId']; _hm0=__import__('re').search(r'(\d+)',str(_hv[0])) if _hv else None      # c5x-rvtmatrix 2026-11-21: ESCAPE guard
        if _hosted and (_hm0 is None or _noid(int(_hm0.group(1)))) and _hw is None and os.environ.get('RVTEDIT_MOVE_UNHOSTED_SPLIT')!='1':      # unhosted (m_hostId -1): m_instOrigin differs from Trf.m_or only by a level offset; move BOTH fields so they stay consistent (old-writer HRU oracle, both moved, opened clean in Revit; moving only Trf.m_or was accepted by the gate and left them disagreeing)
            _hosted=False
        for n,o,e,v in T['log']:
            if n in ('FamilyInstance.m_instOrigin','Trf.m_or') and e-o==24:
                if _hosted and n=='FamilyInstance.m_instOrigin': continue
                if n=='FamilyInstance.m_instOrigin' and any(_n2=='GLine.m_origin' and _e2-_o2==24 for _n2,_o2,_e2,_v2 in T['log']) and struct.unpack_from('<3d',T['rec'],o)==(0.0,0.0,0.0) and os.environ.get('RVTEDIT_MOVE_GLINE')!='0':      # c4x-rvtdiff 2026-11-22: Revit-made move of line-based Facades 976108 leaves the zero m_instOrigin at (0,0,0) (only Trf.m_or and GLine.m_origin move); plain instances with a zero m_instOrigin (Electrical 1391399, Plumbing 1523674/1706267) DO get it shifted
                    continue
                x,y,z=struct.unpack_from('<3d',rec,o); struct.pack_into('<3d',rec,o,x+dx,y+dy,z+dz); nr+=1
        if T['cls']=='FamilyInstance' and any(n=='PointOnFaceDriver.m_xyz' for n,o,e,v in T['log']) and os.environ.get('RVTEDIT_MOVE_FACEHOSTED')!='1':      # c4x-rvtdiff 2026-11-22: Revit-made +1 ft x move of face-hosted Electrical 2024 1462403 also FLIPS FamilyInstance.m_zAxis (0,0,1)->(0,0,-1) besides Trf.m_or and PointOnFaceDriver.m_xyz; the writer would not flip it and no Revit verdict covers face-hosted moves, so refuse
            raise NotImplementedError('move of face-hosted instance refused: Revit also rewrites FamilyInstance.m_zAxis (flip seen on Electrical 2024 1462403) which the writer does not reproduce (RVTEDIT_MOVE_FACEHOSTED=1 to force)')
        if T['cls']=='FamilyInstance' and os.environ.get('RVTEDIT_MOVE_GLINE')!='0':      # c4x-rvtdiff 2026-11-22: Revit-made move of line-based Facades 2024 instance 976108 also shifts its own GLine.m_origin by the delta (q312 BASE->AFTER); the writer moved only Trf.m_or and left the location line stale
            for n,o,e,v in T['log']:
                if n=='GLine.m_origin' and e-o==24:
                    x,y,z=struct.unpack_from('<3d',rec,o); struct.pack_into('<3d',rec,o,x+dx,y+dy,z+dz); nr+=1
        _hp=[(o,e) for n,o,e,v in T['log'] if n=='InsertableInst.m_hostParam' and e-o==8]; _hid=[v for n,o,e,v in T['log'] if n=='InsertableInst.m_hostId']
        import re as _re; _hm=_re.search(r'(\d+)',str(_hid[0])) if _hid else None; _h0=int(_hm.group(1)) if _hm else None
        _hostmoved=_h0 is not None and _h0 in self.__dict__.get('_moved_eids',set())      # c1x-rvtmove 2026-11-16: Revit-made move of host wall 593220 keeps the hosted window's m_hostParam unchanged (distance along the host from its start; both moved); skip the shift when the host was moved earlier in the same session (give the wall op first)
        if _hp and _hid and not _hostmoved and not self.__dict__.get('_nohp') and os.environ.get('RVTEDIT_MOVE_HOSTPARAM')!='0':      # c4x-rvtdiff 2026-11-15: Revit-made door move (house3 301609) changes InsertableInst.m_hostParam 18.0 -> 18.5 together with Trf.m_or; m_hostParam is the distance along the host wall from GLine.m_origin (window 593207: 5.1369 = -96.8646 - -102.0014), so shift it by the move's component along GLine.m_dirVec
            _dv=_hw
            if _dv is not None:
                _nn=(_dv[0]**2+_dv[1]**2+_dv[2]**2)**.5
                _a=(dx*_dv[0]+dy*_dv[1]+dz*_dv[2])/_nn
                if abs(_a)>1e-12:
                    o,e=_hp[0]; struct.pack_into('<d',rec,o,struct.unpack_from('<d',rec,o)[0]+_a); nr+=1
        if not nr and bb is not None and T['cls'] in ('SWall',):      # walls: location line / plane origins are stored as plain points inside the outline
            rec,nr=shift(bytes(rec)); rec=bytearray(rec)
            for n,o,e,v in T['log']:      # c1x-rvtdiff 2026-11-15: the wall's location line GLine.m_origin lies outside the cached outline margin and was skipped by the heuristic (Revit-made wmv6 shifts it)
                if n=='GLine.m_origin' and e-o==24 and bytes(rec[o:e])==bytes(T['rec'][o:e]):
                    x,y,z=struct.unpack_from('<3d',rec,o); struct.pack_into('<3d',rec,o,x+dx,y+dy,z+dz); nr+=1
        if not nr and T['cls']=='WallSweep':      # c1x-rvtmove 2026-11-16: Revit-made +1 ft move of an unjoined host wall (Facades 2024 593220) shifts its WallSweep 593222 only in the two GLine.m_origin points (plus the header box); the hosted sweep follows its wall
            for n,o,e,v in T['log']:
                if n=='GLine.m_origin' and e-o==24:
                    x,y,z=struct.unpack_from('<3d',rec,o); struct.pack_into('<3d',rec,o,x+dx,y+dy,z+dz); nr+=1
        if not nr: raise NotImplementedError('move: class %s has no known origin fields in its record'%T['cls'])
        item=genlib.restamp(bytes(genlib.rekey_item(item,T,bytes(hdr))),self.g.W)
        return bytes(hdr),bytes(rec),item,(nh,nr,ni)
    def move(self,eid,dx,dy,dz=0.0):
        """translate an existing element in place"""
        import rvtgen_e
        self._chk(eid); g=self.g
        _mv=self.__dict__.setdefault('_moved_eids',set())
        if eid in _mv: raise RuntimeError('element %d was already moved in this edit session: a second move is computed from the ORIGINAL record, not the first result (+1 then -1 ft left x=-1), so give the net delta in one move'%eid)
        _mv.add(eid); T=g.template(eid)
        if T['cls']=='SWall' and os.environ.get('RVTEDIT_MOVE_WALL_DEPS')!='1':      # c4x-rvtdiff 2026-11-15: Revit moves hosted/cutting instances and dimensions with their wall (or rolls the move back); this writer moves the wall record only, so refuse when such dependents exist
            _bad=[(i,c) for i,c in ((i,self.g.e.trace(i)[2]['class']) for i in self.dependents(eid)) if c in ('FamilyInstance','LinearDimString')]
            if _bad: _mv.discard(eid); raise NotImplementedError('move of wall %d refused: %d dependent(s) the writer would leave stale (hosted/cutting family instances, dimensions; first %s); Revit itself moves or rejects these (RVTEDIT_MOVE_WALL_DEPS=1 to force)'%(eid,len(_bad),_bad[:3]))
        if T['cls']=='SWall' and os.environ.get('RVTEDIT_MOVE_WALL_TOUCH')!='1':      # c1x-rvtmove 2026-11-16: Revit-made +1 ft move of Facades 2024 wall 802680 auto-joined neighbour 802687 (EndParam, join tweak, +1 element); the writer cannot reproduce that, so refuse when another wall lies within 1 ft of the swept box (tools/rvt_wall_touch.py)
            try:
                import sys as _s; _s.path.insert(0,os.path.join(os.path.expanduser('~/src/rvt-viewer'),'tools')); from rvt_wall_touch import neighbours as _nb
                _n=_nb(self.src,eid,(dx,dy,dz))
            except Exception: _n=[]
            if _n: _mv.discard(eid); raise NotImplementedError('move of wall %d refused: wall(s) %s lie within 1 ft of its swept position; Revit auto-joins touching walls and rewrites them, the writer would not (RVTEDIT_MOVE_WALL_TOUCH=1 to force)'%(eid,_n[:3]))
        if T['cls'] in ('BaseRailing','BaseRailingSym') and os.environ.get('RVTEDIT_MOVE_RAILING')!='1':      # c4x-rvtdiff 2026-11-16: the writer changed only Trf.m_or of the railing; its path sketch (VarSketch), top rail and balusters (dependents) stayed behind
            _mv.discard(eid); raise NotImplementedError('move of %s %d refused: its path sketch, top rail and balusters are separate records that Revit moves with it (RVTEDIT_MOVE_RAILING=1 to force)'%(T['cls'],eid))
        if self._category(T)==-2000280 and os.environ.get('RVTEDIT_MOVE_TITLEBLOCK')!='1':      # c4x-rvtdiff 2026-11-16: Revit-made move/rotate of a title block committed but changed NO element (tb_mv, tb_rot); the writer saved a moved title block
            _mv.discard(eid); raise NotImplementedError('move of title block %d refused: Revit treats it as a no-op (RVTEDIT_MOVE_TITLEBLOCK=1 to force)'%eid)
        if T['cls']=='FamilyInstance' and os.environ.get('RVTEDIT_MOVE_GENERATED')!='1' and not self.__dict__.get('_asm'):      # c4x-rvtdiff 2026-11-16: balusters/posts follow their railing; nested sub-components follow their parent instance
            _own=self._generated_owner(T,eid)
            if _own and _own[0]!='FamilyInstance': _mv.discard(eid); raise NotImplementedError('move of %d refused: generated by / nested in %s %d (RVTEDIT_MOVE_GENERATED=1 to force)'%(eid,_own[0],_own[1]))
            _par=_own[1] if _own else eid; _kids=self._nested_children(g.template(_par) if _par!=eid else T,_par)
            if (_own or _kids) and _kids:
                _pc=self._category(g.template(_par) if _par!=eid else T); _verified=(_pc in (-2000014,-2000023))      # Windows/Doors parents: VM-verified (house3 2024 window 301612 + 4 nested generic models: opens clean, readback == Revit-made move)
                if os.environ.get('RVTEDIT_MOVE_NESTED')!='1' and not (_verified and os.environ.get('RVTEDIT_MOVE_NESTED')!='0'): _mv.discard(eid); raise NotImplementedError('move of %d refused: it is part of a nested assembly (parent %d, %d sub-component(s) %s) that Revit moves together (RVTEDIT_MOVE_NESTED=1 moves the whole assembly: parent hostParam+Trf, children Trf only; VM-verified only for window/door parents, which move by default)'%(eid,_par,len(_kids),_kids[:4]))
                self.__dict__['_asm']=True
                try:
                    _mv.discard(eid); self.move(_par,dx,dy,dz)      # parent: normal hosted logic (hostParam + Trf)
                    self.__dict__['_nohp']=True
                    for _k in _kids:
                        _mv.discard(_k); self.move(_k,dx,dy,dz)      # children: Trf only (witness gm_mv: no hostParam change on the children)
                finally: self.__dict__['_asm']=False; self.__dict__['_nohp']=False
                self.__dict__.setdefault('_asm_moved',[]).append((eid,_par,list(_kids),dx,dy,dz)); _mv.add(eid); return
        if T['cls']=='FamilyInstance' and os.environ.get('RVTEDIT_MOVE_CURVEDRIVEN')!='1':      # c4x-rvtdiff 2026-11-15: Revit-made move of a joined beam lengthens it, changes setbacks and swaps in a new derived symbol (not a rigid translate); the writer only moves the origin, so refuse curve-driven instances
            if any(l[1]=='FamInstCurveDriver.m_setbacks' for l in self.g.e.trace(eid)[3]): _mv.discard(eid); raise NotImplementedError('move of curve-driven family instance %d (beam/brace) refused: Revit resizes it and re-points a derived symbol, the writer would leave a rigid stale copy (RVTEDIT_MOVE_CURVEDRIVEN=1 to force)'%eid)
        if T['cls']=='FamilyInstance' and os.environ.get('RVTEDIT_MOVE_HOSTED_OFFWALL')!='1':      # c4x-rvtdiff 2026-11-15: Revit opens a window moved perpendicular to its host wall clean and keeps it there (Facades 2024: +0.5 ft off a 0.83 ft wall put it outside the wall face), so the writer must not save it; only motion along the wall (GLine.m_dirVec) and vertically is allowed
            _dv=self._wall_host_dir(T)      # None unless the host is a straight wall (columns/levels/other hosts are not constrained here)
            if _dv is not None:
                _n=(_dv[0]**2+_dv[1]**2)**.5
                _perp=abs(-dx*_dv[1]+dy*_dv[0])/_n if _n>1e-9 else 0.0
                if _perp>1e-6: _mv.discard(eid); raise NotImplementedError('move of hosted instance %d refused: %.4f ft of the move is perpendicular to its host wall (Revit would keep it off the wall); move along the wall or vertically (RVTEDIT_MOVE_HOSTED_OFFWALL=1 to force)'%(eid,_perp))
        if T['cls']=='SWall':      # template() guesses a small unrelated record for walls; the wall's own zone item is the one locate() reports
            z=g.locate(eid)['zone']; assert len(z)==1; T['item']=bytes(g.bj[z[0][0]+4:z[0][0]+z[0][1]])
        try: hdr,rec,item,cnt=self._shifted(T,dx,dy,dz)
        except NotImplementedError: _mv.discard(eid); raise      # the caller falls back to move_annotation (TextNote ...): the eid must not look already moved
        for _pt,_fn,_oc,_nb in self.__dict__.get('_derived',{}).get(eid,()):      # c5x-opussolvergeom: solver change-set (rvt-ballet solver/spatial.py), derived fields by decoded name, same length only
            _L=[(o,e) for n,o,e,v in T['log' if _pt=='rec' else 'hlog'] if n==_fn]; _o,_e=_L[_oc]; assert _e-_o==len(_nb),(_fn,_e-_o,len(_nb))
            if _pt=='rec': rec=bytearray(rec); rec[_o:_e]=_nb; rec=bytes(rec)
            else: hdr=bytearray(hdr); hdr[_o:_e]=_nb; hdr=bytes(hdr)
        _sk=os.environ.get('MV_SKIP','')      # bisect knob: keep the original header / record / zone item
        if 'h' in _sk: hdr=T['hdr']
        if 'r' in _sk: rec=T['rec']
        if 'i' in _sk: item=T['item']
        i0=g.e.trace(eid)[1]; ed=[]; a,b=T['rec'],rec; k=0
        while k<len(a):      # same-length rewrite: group the changed spans, hand them to the merged record editor
            if a[k]!=b[k]:
                j=k
                while j<len(a) and (a[j]!=b[j] or (j+1<len(a) and a[j+1]!=b[j+1])): j+=1
                ed.append((i0+k,j-k,bytes(b[k:j]))); k=j
            else: k+=1
        self._rec_edit(eid,ed); g.replace_existing(eid,hdr=hdr)
        start=g.bj.find(T['item'])
        if start>=0 and g.bj.find(T['item'],start+1)>=0:      # identical bytes elsewhere: take this element's own zone entry
            c=[st for st,ln in g.locate(eid)['zone'] if bytes(g.bj[st:st+len(T['item'])])==T['item']]; assert len(c)==1,'zone item not unique'; start=c[0]
        assert start>=0,'zone item not found'
        _g0=set(self.__dict__.get('_g0zone',{}).get(eid,()))      # c5x-opussolvergeom G0: zone fields Revit translates by d (learned table, solver/rules/geom.py), set by decoded name
        if _g0:
            import struct as _st; item=bytearray(item); _dd=g.e.m.dec
            for _zs,_zl in g.locate(eid)['zone']:
                if not (_zs<=start<_zs+_zl): continue
                _dd.log=[]; _dd.trace=True; _dd.record(g.bj,_zs,False)
                for _l in _dd.log:
                    if _l[1] in _g0 and _l[3]>_l[2] and (_l[3]-_l[2])%24==0 and start<=_l[2] and _l[3]<=start+len(item):
                        _n=(_l[3]-_l[2])//8; _v=_st.unpack_from('<%dd'%_n,g.bj,_l[2])
                        _st.pack_into('<%dd'%_n,item,_l[2]-start,*[_v[k]+(dx,dy,dz)[k%3] for k in range(_n)])
            import genlib as _gl; item=_gl.restamp(bytes(item),self.g.W)      # stamp-lo = Adler32 of the item body: always recomputed after the patch
        pt=g.pt; old=T['item']
        g.edits=getattr(g,'edits',[])+[(start,lambda: rvtgen_e._spans(pt,start,old,item))]
        return dict(hdr=cnt[0],rec=cnt[1],item=cnt[2])
    def resize_wall_end(self,eid,dlen):
        """c1x-rvtmove 2026-11-30: extend the end of an ISOLATED straight wall running along +x by dlen ft (witnessed 2025 only; rule in rvtballet.wallresize)."""
        import struct,genlib,sys
        sys.path.insert(0,os.path.expanduser('~/src/rvt-viewer')); from rvtballet.wallresize import resize_wall_end as _rw
        self._chk(eid); g=self.g
        if eid in self.__dict__.setdefault('_moved_eids',set()): raise RuntimeError('element %d already edited in this session'%eid)
        T=g.template(eid)
        if T['cls']!='SWall': raise NotImplementedError('resize: not a wall')
        z=g.locate(eid)['zone']; assert len(z)==1; T['item']=bytes(g.bj[z[0][0]+4:z[0][0]+z[0][1]])
        Lr={n:(o,e) for n,o,e,_ in T['log']}; hl={n:(o,e) for n,o,e,_ in T['hlog']}
        ep=struct.unpack_from('<2d',T['rec'],Lr['GCurve.m_endParams'][0]); org=struct.unpack_from('<3d',T['rec'],Lr['GLine.m_origin'][0]); dv=struct.unpack_from('<3d',T['rec'],Lr['GLine.m_dirVec'][0])
        if abs(dv[0]-1)<1e-12 and dv[1]==0 and dv[2]==0 and ep[0]==0: ax=0      # +x (witnessed 2025 x2)
        elif abs(dv[1]-1)<1e-12 and dv[0]==0 and dv[2]==0 and ep[0]==0: ax=1      # +y (witnessed 2025, c1xwy)
        else: raise NotImplementedError('resize refused: only walls along +x or +y starting at param 0 are witnessed')
        bb=struct.unpack_from('<6d',T['hdr'],hl['Outline.m_minmax'][0]); L=ep[1]; endx=org[ax]+L; h=bb[5]-bb[2]
        if abs(bb[3+ax]-endx)>1e-9: raise NotImplementedError('resize refused: outline max is not the wall end')
        if any(c in ('FamilyInstance','LinearDimString') for c in (g.e.trace(i)[2]['class'] for i in self.dependents(eid))): raise NotImplementedError('resize refused: dependents')
        if self.joined_walls(eid): raise NotImplementedError('resize refused: wall is joined')
        rec,item=_rw(bytes(T['rec']),bytes(T['item']),L,endx,dlen,h)
        pairs=[(endx,endx+dlen)]; hdr=bytes(T['hdr']); o=struct.pack('<d',endx)
        if hdr.count(o)<1: raise NotImplementedError('resize refused: header outline end not found')
        hdr=hdr.replace(o,struct.pack('<d',endx+dlen)); W=self.g.W if hasattr(self.g,'W') else 4
        item=genlib.restamp(bytes(genlib.rekey_item(bytearray(item),T,hdr)),W)
        self.__dict__['_moved_eids'].add(eid)
        i0=g.e.trace(eid)[1]; ed=[]; a,b=T['rec'],rec; k=0
        while k<len(a):
            if a[k]!=b[k]:
                j=k
                while j<len(a) and (a[j]!=b[j] or (j+1<len(a) and a[j+1]!=b[j+1])): j+=1
                ed.append((i0+k,j-k,bytes(b[k:j]))); k=j
            else: k+=1
        self._rec_edit(eid,ed); g.replace_existing(eid,hdr=hdr)
        start=g.bj.find(T['item']); assert start>=0
        import rvtgen_e; pt=g.pt; old=T['item']
        g.edits=getattr(g,'edits',[])+[(start,lambda: rvtgen_e._spans(pt,start,old,item))]
        return dict(rec=len(ed),item=sum(1 for x,y in zip(old,item) if x!=y))
    def _rotated(self,T,deg,cx=None,cy=None):
        """(hdr,rec,item) of template T rotated by deg about the vertical axis through (cx,cy) (default: its instance origin). Points (triples inside the cached
        outline) rotate about the axis, unit-vector triples (normals/directions) rotate about the origin, RefDir and Trf.m_3x3 rotate, the outline is
        recomputed from the rotated corners."""
        import struct,math,genlib
        a=math.radians(deg); co,si=math.cos(a),math.sin(a); co,si=(round(co) if abs(co-round(co))<1e-12 else co),(round(si) if abs(si-round(si))<1e-12 else si); L={n:(o,e) for n,o,e,_ in T['log']}      # multiples of 90 deg give exact 0/+-1 like Revit (cos 90 deg = 6.1e-17 otherwise)
        io=L['FamilyInstance.m_instOrigin'][0]; ox,oy,oz=struct.unpack_from('<3d',T['rec'],io); cx=ox if cx is None else cx; cy=oy if cy is None else cy
        hl={n:(o,e) for n,o,e,_ in T['hlog']}
        nobb='Outline.m_minmax' not in hl      # 2020/2022 header variant (m_pBBox null): no cached outline to rotate, only the record (RefDir, Trf) changes, as in _shifted
        if nobb: ho=0; bb=(ox,oy,oz,ox,oy,oz)
        else: ho=hl['Outline.m_minmax'][0]; bb=struct.unpack_from('<6d',T['hdr'],ho)
        eps=1e-6
        P=lambda x,y:(cx+co*(x-cx)-si*(y-cy), cy+si*(x-cx)+co*(y-cy)); V=lambda x,y:(co*x-si*y, si*x+co*y)
        corners=[P(x,y) for x in (bb[0],bb[3]) for y in (bb[1],bb[4])]; nb=(min(c[0] for c in corners),min(c[1] for c in corners),bb[2],max(c[0] for c in corners),max(c[1] for c in corners),bb[5])
        def rot(buf,zone):
            """outline boxes (header, first bytes of the zone item) are axis-aligned: old corner -> matching corner of the new box. The cached BRep behind them stays in
            symbol coordinates (Revit's own rotate leaves it), only the item's copy of Trf.m_3x3 changes (below)."""
            b=bytearray(buf); o=self.g.W+8 if buf is not T['hdr'] else self.g.W+4      # leave the leading [id][stamp][length] words alone
            anchors=[(x,y,z) for x in (bb[0],bb[3]) for y in (bb[1],bb[4]) for z in (bb[2],bb[5])]+[(ox,oy,oz)]
            isanchor=lambda x,y,z: any(abs(x-a)<1e-7 and abs(y-b_)<1e-7 and abs(z-c)<1e-7 for a,b_,c in anchors)      # Revit's own rotate moves only the origin and the outline corners of the zone box (see _shifted)
            while o<=len(b)-24:
                x,y,z=struct.unpack_from('<3d',b,o)
                if o<zone and x==x and y==y and z==z and all(w==0.0 or abs(w)>1e-9 for w in (x,y,z)) and abs(x*x+y*y+z*z-1)>1e-9 and isanchor(x,y,z) and bb[0]-eps<=x<=bb[3]+eps and bb[1]-eps<=y<=bb[4]+eps and bb[2]-eps<=z<=bb[5]+eps and abs(x)+abs(y)+abs(z)>0:
                    px,py=P(x,y)
                    if abs(x-bb[0])<eps: px=nb[0]
                    elif abs(x-bb[3])<eps: px=nb[3]
                    if abs(y-bb[1])<eps: py=nb[1]
                    elif abs(y-bb[4])<eps: py=nb[4]
                    struct.pack_into('<3d',b,o,px,py,z); o+=24; continue
                if o>=zone and os.environ.get('BREP','2')=='2' and x==x and y==y and z==z and bb[0]-eps<=x<=bb[3]+eps and bb[1]-eps<=y<=bb[4]+eps and bb[2]-eps<=z<=bb[5]+eps and o+72<=len(b):
                    # face-frame block learnt from Revit's own rotate: [point][unit vec][unit vec]; only these are rotated
                    nrm=lambda off: struct.unpack_from('<3d',b,off)
                    v1=nrm(o+24); v2=nrm(o+48)
                    isu=lambda v: all(w==w and abs(w)<=1.0000001 for w in v) and abs(v[0]**2+v[1]**2+v[2]**2-1)<1e-9      # |component|<=1 first: garbage doubles (1e200) overflow the square
                    if isu(v1) and isu(v2):
                        px,py=P(x,y); struct.pack_into('<3d',b,o,px,py,z)
                        for k,v in ((24,v1),(48,v2)):
                            vx,vy=V(v[0],v[1]); struct.pack_into('<3d',b,o+k,vx,vy,v[2])
                        o+=72; continue
                if o>=zone and os.environ.get('BREP','2')=='1' and x==x and y==y and z==z:
                    if bb[0]-eps<=x<=bb[3]+eps and bb[1]-eps<=y<=bb[4]+eps and bb[2]-eps<=z<=bb[5]+eps and abs(x)+abs(y)+abs(z)>0:
                        px,py=P(x,y); struct.pack_into('<3d',b,o,px,py,z); o+=24; continue
                    vs=float(os.environ.get('VEC','1'))
                    if vs!=0 and abs(x*x+y*y+z*z-1)<1e-9 and abs(x)<=1 and abs(y)<=1 and (abs(x)>1e-12 or abs(y)>1e-12):
                        vx,vy=V(x,y) if vs>0 else (co*x+si*y,-si*x+co*y); struct.pack_into('<3d',b,o,vx,vy,z); o+=24; continue
                o+=1
            return b
        if nobb: hdr=bytearray(T['hdr']); item=bytearray(T['item'])
        else: hdr=rot(T['hdr'],10**9); item=rot(T['item'],int(os.environ.get('AABB_BELOW','200'))); struct.pack_into('<6d',hdr,ho,*nb)
        # the header outline triples were rotated as points above; then overwritten with the recomputed box
        rec=bytearray(T['rec'])
        for n,o,e,v in T['log']:
            if n=='FamilyInstance.m_RefDir':
                x,y,z=struct.unpack_from('<3d',rec,o); vx,vy=V(x,y); struct.pack_into('<3d',rec,o,vx,vy,z)
            if n=='Trf.m_3x3':
                m=[list(struct.unpack_from('<3d',rec,o+24*r)) for r in range(3)]
                # Revit stores M' = R * M (rotation applied to the columns)
                for j in range(3):
                    x,y=m[0][j],m[1][j]; m[0][j]=co*x-si*y; m[1][j]=si*x+co*y
                for r in range(3): struct.pack_into('<3d',rec,o+24*r,*m[r])
        for n,o,e,v in T['log']:
            if n=='Trf.m_3x3':
                old=bytes(T['rec'][o:o+72]); new=bytes(rec[o:o+72]); k=-1       # located in the UNMODIFIED item: rot() above may have touched the block
                while True:
                    k=T['item'].find(old,k+1)
                    if k<0: break
                    item[k:k+72]=new
        item=genlib.restamp(bytes(genlib.rekey_item(item,T,bytes(hdr))),self.g.W)
        return bytes(hdr),bytes(rec),item
    def rotate(self,eid,deg):
        import rvtgen_e
        g=self.g
        if deg%360==0: self._chk(eid); return      # c1x-rvtdiff 2026-11-15: a full-turn rotate is a strict no-op (0 deg used to rewrite the header outline with ulp noise)
        _mv=self.__dict__.setdefault('_moved_eids',set())
        if eid in _mv: raise RuntimeError('element %d was already moved/rotated in this edit session: edits of one element do not compose (each is computed from the ORIGINAL record); give the net change in one call'%eid)
        _mv.add(eid); T=g.template(eid)
        if T['cls']=='SWall':      # c1x-rvtmove 2026-11-15: isolated straight wall only (Revit witness c1xwiso26, 2026: 1 element changed, 10 numeric fields + outline box, record length unchanged); opt-in until the Revit VM has opened it
            if os.environ.get('RVTBALLET_ENABLE_WALLROTATE')!='1': raise NotImplementedError('rotate of walls is switched off (set RVTBALLET_ENABLE_WALLROTATE=1 for isolated straight walls); refusing')
            hdr,rec,item=self._rotated_wall(T,deg)
        elif T['cls']=='FamilyInstance' and os.environ.get('RVTEDIT_ROTATE_HOSTED')!='1' and self._wall_host_dir(T) is not None:      # c4x-rvtdiff 2026-11-15: Revit-made rotate:301609:30 of a wall-hosted door committed but changed NO element (door_rot BASE->AFTER 0 changed); the writer used to save a rotated door Revit never produces
            _mv.discard(eid); raise NotImplementedError('rotate of wall-hosted instance %d refused: Revit leaves a hosted instance on its host (witness door_rot, no change)'%eid)
        elif T['cls'].endswith('Wall'): raise NotImplementedError('rotate of %s refused: only isolated straight walls (SWall) have a verified rotation'%T['cls'])
        elif T['cls']!='FamilyInstance' and os.environ.get('RVTEDIT_ROTATE_ANYCLASS')!='1': _mv.discard(eid); raise NotImplementedError('rotate of %s refused: only FamilyInstance (non-hosted) and isolated straight walls have a verified rotation'%T['cls'])      # c4x-rvtdiff 2026-11-15: Floor rotate used to die on a missing m_instOrigin field
        elif T['cls']=='FamilyInstance' and os.environ.get('RVTEDIT_MOVE_GENERATED')!='1' and self._nested_children(T,eid):      # c4x-rvtdiff 2026-11-16: parent side of the nested rule (Revit moves/rotates the whole assembly)
            _k=self._nested_children(T,eid); _mv.discard(eid); raise NotImplementedError('rotate of %d refused: it has %d nested sub-component(s) %s that Revit rotates with it (RVTEDIT_MOVE_GENERATED=1 to force)'%(eid,len(_k),_k[:4]))
        elif self._category(T)==-2000280 and os.environ.get('RVTEDIT_MOVE_TITLEBLOCK')!='1':      # c4x-rvtdiff 2026-11-16: see move
            _mv.discard(eid); raise NotImplementedError('rotate of title block %d refused: Revit treats it as a no-op (RVTEDIT_MOVE_TITLEBLOCK=1 to force)'%eid)
        elif T['cls']=='FamilyInstance' and os.environ.get('RVTEDIT_MOVE_GENERATED')!='1' and self._generated_owner(T,eid):      # c4x-rvtdiff 2026-11-16: same as move: balusters follow their railing
            _oc,_own=self._generated_owner(T,eid); _mv.discard(eid); raise NotImplementedError('rotate of %d refused: generated by %s %d (balusters/posts follow their railing; RVTEDIT_MOVE_GENERATED=1 to force)'%(eid,_oc,_own))
        elif os.environ.get('RVTEDIT_ROTATE_CURVEDRIVEN')!='1' and any(l[1]=='FamInstCurveDriver.m_setbacks' for l in g.e.trace(eid)[3]):      # c4x-rvtdiff 2026-11-15: the writer rotated only Trf/RefDir of a beam, leaving its location curve and derived symbol stale (same reason as the move guard)
            _mv.discard(eid); raise NotImplementedError('rotate of curve-driven family instance %d (beam/brace) refused: writer would rotate only the transform and leave the location curve stale (RVTEDIT_ROTATE_CURVEDRIVEN=1 to force)'%eid)
        elif T['cls']=='FamilyInstance' and os.environ.get('RVTEDIT_ROTATE_LINEBASED')!='1' and any(l[1]=='GLine.m_origin' for l in g.e.trace(eid)[3]):      # c4x-rvtdiff 2026-11-22: a line-based instance (Facades 2024 976108) carries its own GLine location line, which Revit moves with it (q312); no Revit-made rotate of one exists and the writer would rotate only the transform and leave the line stale
            _mv.discard(eid); raise NotImplementedError('rotate of line-based family instance %d refused: its GLine location line would stay stale (no Revit-made rotate witness; RVTEDIT_ROTATE_LINEBASED=1 to force)'%eid)
        else: hdr,rec,item=self._rotated(T,deg)
        if len(rec)==len(T['rec']):      # same length: merge into the record editor like move (a whole-record replace here raced the other edits of the record, e.g. a parameter insertion, at the same key and truncated it)
            i0=g.e.trace(eid)[1]; ed=[]; a,b=T['rec'],rec; k=0
            while k<len(a):
                if a[k]!=b[k]:
                    j=k
                    while j<len(a) and (a[j]!=b[j] or (j+1<len(a) and a[j+1]!=b[j+1])): j+=1
                    ed.append((i0+k,j-k,bytes(b[k:j]))); k=j
                else: k+=1
            if ed: self._rec_edit(eid,ed)
            g.replace_existing(eid,hdr=hdr)
        else: g.replace_existing(eid,hdr=hdr,rec=rec)
        start=g.bj.find(T['item']); pt=g.pt; old=T['item']
        g.edits=getattr(g,'edits',[])+[(start,lambda: rvtgen_e._spans(pt,start,old,item))]
    def _rotated_wall(self,T,deg):
        """(hdr,rec,item) of an ISOLATED straight SWall rotated by deg about the vertical axis through the centre of its outline box (the midpoint of a straight wall). Points inside the outline (+2 ft margin) rotate,
        unit vectors rotate, the outline box (header and its two copies in the item) is the tight box of the rotated solid corners, symmetric about the pivot. Matches Revit's own RotateElement of an isolated wall
        to float rounding (witness c1xwiso26). Refused unless the record shows no joins, embeds, constraints, join tweaks, lock."""
        import struct,math,genlib,re
        W=self.g.W; vals={n:(o,e,v) for n,o,e,v in T['log']}
        def empty(n): return n in vals and vals[n][1]-vals[n][0]==4 and str(vals[n][2]) in ('[]','None','0','()')
        need=('Element.m_constrInfo','VWall.m_embeddedTo','CurveDriver.m_sideJoins','CurveDriver.m_controlJoinsSet','VWallDriver.m_noJoinAtMidEnds','WallJoinTweakGStep.m_affectedEdgesTags','WallJoinTweakGStep.m_idGeomJoined','WallJoinTweakGStep.m_healingParents')
        bad=[n for n in need if not empty(n)]
        if bad or ('Element.m_locked' in vals and str(vals['Element.m_locked'][2]) not in ('0','False')) or 'GLine.m_origin' not in vals or sum(1 for n,o,e,v in T['log'] if n=='Plane.m_origin')<4:
            raise NotImplementedError('rotate of this wall refused: not an isolated straight wall (joins/embeds/constraints/lock present or no straight location line: %s)'%(bad or 'layout'))
        hl={n:(o,e) for n,o,e,_ in T['hlog']}
        if 'Outline.m_minmax' not in hl: raise NotImplementedError('rotate of wall refused: no cached outline in the header')
        ho=hl['Outline.m_minmax'][0]; bb=struct.unpack_from('<6d',T['hdr'],ho); eps=2.0
        th=math.radians(deg); c,s=math.cos(th),math.sin(th); c=round(c) if abs(c-round(c))<1e-12 else c; s=round(s) if abs(s-round(s))<1e-12 else s
        px,py=(bb[0]+bb[3])/2,(bb[1]+bb[4])/2
        P=lambda x,y:(px+c*(x-px)-s*(y-py), py+s*(x-px)+c*(y-py)); V=lambda x,y:(c*x-s*y,s*x+c*y)
        isbb=lambda x,y: any(abs(x-X)<1e-9 for X in (bb[0],bb[3])) and any(abs(y-Y)<1e-9 for Y in (bb[1],bb[4]))
        solid=[]
        # c1x-rvtdiff 2026-11-16: named fields are transformed by their field-log offset (Facades 2024 wall 802667: GLine.m_origin lies 3 ft outside the outline box and unit vectors with 1e-15 noise failed the scan, so the scan alone left GLine/xVec unrotated while the planes rotated = inconsistent wall)
        _ex={}
        for _n,_o,_e,_v in T['log']:
            if _e-_o==24 and _n in ('GLine.m_origin','Plane.m_origin'): _ex[_o]='P'
            elif _e-_o==24 and _n in ('GLine.m_dirVec','Plane.m_xVec','Plane.m_yVec'): _ex[_o]='V'
        def xf(buf,named=False):
            b=bytearray(buf); o=W+8
            while o<=len(b)-24:
                if named and o in _ex:
                    x,y,z=struct.unpack_from('<3d',b,o)
                    nx,ny=(P(x,y) if _ex[o]=='P' else V(x,y)); struct.pack_into('<3d',b,o,nx,ny,z); o+=24; continue
                x,y,z=struct.unpack_from('<3d',b,o)
                if x==x and y==y and z==z and all(w==0.0 or abs(w)>1e-9 for w in (x,y,z)) and abs(x)+abs(y)+abs(z)>0:
                    if abs(x)<=1 and abs(y)<=1 and abs(z)<=1 and abs(x*x+y*y+z*z-1)<1e-9:
                        nx,ny=V(x,y); struct.pack_into('<3d',b,o,nx,ny,z); o+=24; continue
                    if bb[0]-eps<=x<=bb[3]+eps and bb[1]-eps<=y<=bb[4]+eps and bb[2]-eps<=z<=bb[5]+eps:
                        if not isbb(x,y): solid.append(P(x,y))
                        nx,ny=P(x,y); struct.pack_into('<3d',b,o,nx,ny,z); o+=24; continue
                o+=1
            return b
        rec=xf(T['rec'],True); item=xf(T['item'])
        if not solid: raise NotImplementedError('rotate of wall refused: no solid corners found in the record')
        hx=max(abs(p[0]-px) for p in solid); hy=max(abs(p[1]-py) for p in solid); nb=struct.pack('<6d',px-hx,py-hy,bb[2],px+hx,py+hy,bb[5])
        old=struct.pack('<6d',*bb); k=-1; nrep=0
        while True:
            k=bytes(T['item']).find(old,k+1)
            if k<0: break
            item[k:k+48]=nb; nrep+=1
        if nrep<1: raise NotImplementedError('rotate of wall refused: the outline box was not found in the item')
        hdr=bytearray(T['hdr']); hdr[ho:ho+48]=nb
        item=genlib.restamp(bytes(genlib.rekey_item(item,T,bytes(hdr))),W)
        return bytes(hdr),bytes(rec),item
    def _tgen(self,tid):
        """Gen holding the template element tid (its own partition); the receiving partition is self.g's"""
        pn=self.g.e.trace(tid)[0]
        if pn==self.g.pn: return self.g
        if self.sg is None or self.sg.pn!=pn:
            _p=os.environ.get('PART'); os.environ['PART']=pn
            try: self.sg=rvtgen.Gen(self.src)
            finally:
                if _p is None: os.environ.pop('PART',None)
                else: os.environ['PART']=_p
        return self.sg
    def add_copy(self,tid,dx,dy,dz=0.0,nid=None,extra=None):
        """new element = copy of tid translated by (dx,dy,dz), registered in Global/Latest next to tid. Works for families with m_instOrigin.
        nid: preallocated new id; extra: more old->new id substitutions (group copy: members and group name each other)"""
        import genlib,genlib2,struct
        g=self.g; T=self._tgen(tid).template(tid); hdr,rec,item,cnt=self._shifted(T,dx,dy,dz)
        if nid is None: nid=g.nextid; g.nextid+=1
        m=dict(extra or {}); m[tid]=nid
        W=g.W
        hdr=bytes(genlib2.rep_many(hdr,m,W)); rec=bytearray(genlib2.rep_many(rec,m,W)); rec[4:4+W]=nid.to_bytes(W,'little'); rec=g.stamp(bytes(rec)); item=genlib.restamp(bytes(genlib2.rep_many(item,m,W)),W)
        g.new.append((hdr,rec,item,nid)); g.rows.append(self._newrow(T,nid)); self._register(tid,nid); return nid
    def group_members(self,gid):
        import re
        log=self._tgen(gid).e.trace(gid)[3]; ms=[]
        for l in log:
            if l[1]=='ElementIdPlusIndex.m_elementId':
                x=int(re.search(r'(\d+)',str(l[4])).group(1))
                if x not in ms: ms.append(x)
        return ms
    def move_group(self,gid,dx,dy,dz=0.0):
        """Revit's MoveElement on a group moves the group element and every member (gt_group: Trf.m_or / Plane.m_origin of the group, m_instOrigin / Trf.m_or of each member)"""
        r=[self.move(gid,dx,dy,dz)]
        for m in self.group_members(gid): r.append(self.move(m,dx,dy,dz))
        return r
    def add_group_copy(self,gid,dx,dy,dz=0.0):
        """CopyElement of a group: one copy of each member plus a copy of the group that lists the new members, members point at the new group (Revit: members first, then the group, ids consecutive)"""
        ms=self.group_members(gid); g=self.g
        nm=[]
        for _ in ms: nm.append(g.nextid); g.nextid+=1
        ng=g.nextid; g.nextid+=1; mp=dict(zip(ms,nm)); mp[gid]=ng
        for m,n in zip(ms,nm): self.add_copy(m,dx,dy,dz,nid=n,extra=mp)
        self.add_copy(gid,dx,dy,dz,nid=ng,extra=mp); return ng,nm
    def add_tag(self,tid,target,dx=0.0,dy=0.0):
        """new IndependentTag = copy of tag tid retargeted to element target (same view/type), head moved by (dx,dy); the target's header deletion list is NOT changed (as Revit)"""
        import genlib,genlib2,struct
        if target==tid: raise SystemExit('REFUSED: a tag cannot tag itself')
        try: _tr=self._tgen(target).e.trace(target)
        except Exception: raise SystemExit('REFUSED: no element with id %d to tag'%target)
        if str(_tr[2].get('class')) in ('IndependentTag','TextNote','Viewport') or str(_tr[2].get('class')).startswith('DBView'): raise SystemExit('REFUSED: target %d is an annotation/view, not a taggable model element'%target)
        g=self.g; T=self._tgen(tid).template(tid); L={n:(o,e,v) for n,o,e,v in T['log']}; old=[int(x) for n,o,e,v in T['log'] if n=='RoomBoundingItem.m_linkInstOrHostId' for x in __import__('re').findall(r'\d+',str(v)) if int(x)<2**40 and int(x)!=(1<<8*self.g.W)-1][0]      # c2x-opusadds q91: skip the invalid-id sentinel; on 4-byte years -1 is 4294967295 < 2**40, was taken as the old target and EVERY -1 id of the tag (14 on rst_basic 2023) was rewritten to the new target: Revit 2023 silently dropped the tag (VM q90j/q90k)       # first tagged host (2024: TaggedElem.m_taggedId, 2026: ReferenceIdKey)
        nid=g.nextid; g.nextid+=1; m={tid:nid,old:target}
        hdr=bytes(genlib2.rep_many(T['hdr'],m,self.g.W)); rec=bytearray(genlib2.rep_many(T['rec'],m,self.g.W)); item=bytearray(genlib2.rep_many(T['item'],m,self.g.W)); rec[4:4+self.g.W]=nid.to_bytes(self.g.W,'little')
        o=L['TagOrientationCell.m_headLocation'][0]; x,y,z=struct.unpack_from('<3d',rec,o); struct.pack_into('<3d',rec,o,x+dx,y+dy,z)
        rec=g.stamp(bytes(rec)); item=genlib.restamp(bytes(item),self.g.W)
        r=bytearray(self._newrow(T,nid))
        g.new.append((hdr,rec,item,nid)); g.rows.append(bytes(r)); self._register(tid,nid)
        if os.environ.get('RVTEDIT_TAG_TARGET_DELETION')=='1': self._hdr_add(target,{'ElementParents.m_deletion':[nid]})      # c2x-opusadds q90: off by default. Revit lists NO IndependentTag in its target's m_deletion (rst_basic 2023: 30 of 30 vendor tags and Revit's own new tag (witness wit2/w2023 tag.rvt) occur 5 times, own records only; ours had 6); a later delete of our tag would leave a dangling id, as q82 did for text
        return nid
    def add_text(self,tid,x,y,text):
        """new TextNote = copy of single-line text note tid at (x,y) (view coordinates) with new text; widths scaled by the character count, header outline moved; the owner view's deletion list names it"""
        if not text.strip(): raise SystemExit('REFUSED: empty text note (zero-width note; Revit deletes or rejects it)')
        if any(ord(c)<32 for c in text): raise SystemExit('REFUSED: control characters/newlines in text note text are not supported (a bare LF is dropped by RTF, silently merging lines)')
        import genlib,genlib2,struct,re
        g=self.g; T=self._tgen(tid).template(tid); L={n:(o,e,v) for n,o,e,v in T['log']}
        if str(T.get('cls'))!='TextNote' or 'RtfData.m_arrRtfStream' not in L: raise SystemExit('REFUSED: template %d is %s, not a TextNote with RTF text; nothing written'%(tid,T.get('cls')))
        nid=g.nextid; g.nextid+=1; m={tid:nid}
        hdr=bytearray(genlib2.rep_many(T['hdr'],m,self.g.W)); rec=bytearray(genlib2.rep_many(T['rec'],m,self.g.W)); item=bytearray(genlib2.rep_many(T['item'],m,self.g.W)); rec[4:4+self.g.W]=nid.to_bytes(self.g.W,'little')
        o,e,_=L['RtfData.m_arrRtfStream']; rtf=bytes(rec[o+4:e]); mt=re.search(rb'\\fs\d+ (.*?)\\par',rtf,re.S); assert mt,'not a single-run text note'; old=mt.group(1).decode('cp1252')
        esc=''.join('\\'+c if c in '\\{}' else (c if ord(c)<128 else "\\'%02x"%ord(c.encode('cp1252'))) for c in text).encode('ascii')
        rtf=rtf[:mt.start(1)]+esc+rtf[mt.end(1):]; rec[o:e]=struct.pack('<I',len(rtf))+rtf
        k=len(text)/max(len(old),1)
        for f in ('TextElement.m_lineWidth','TextElement.m_maxWidth','TextElement.m_trueWidth'):
            if f in L and L[f][0]<o: struct.pack_into('<d',rec,L[f][0],struct.unpack_from('<d',rec,L[f][0])[0]*k)
        oo=L['TextElement.m_orig'][0]; ox,oy,oz=struct.unpack_from('<3d',rec,oo); struct.pack_into('<3d',rec,oo,x,y,oz)
        hl={n:(a,b) for n,a,b,_ in T['hlog']}
        if 'Outline.m_minmax' in hl:
            a=hl['Outline.m_minmax'][0]; b=struct.unpack_from('<6d',hdr,a); w=(b[3]-b[0])*k; struct.pack_into('<6d',hdr,a,b[0]+x-ox,b[1]+y-oy,b[2],b[0]+x-ox+w,b[4]+y-oy,b[5])
        owner=int(re.search(r'EID\((\d+)\)',str({n:v for n,o_,e_,v in T['log']}['Element.m_ownerDBViewId'])).group(1))
        rec=g.stamp(bytes(rec)); item=genlib.restamp(bytes(item),self.g.W)
        r=bytearray(self._newrow(T,nid))
        g.new.append((bytes(hdr),rec,item,nid)); g.rows.append(bytes(r)); self._register(tid,nid)
        if os.environ.get('RVTEDIT_TN_VIEW_DELETION')=='1': self._hdr_add(owner,{'ElementParents.m_deletion':[nid]})      # c2x-opusadds q86: off by default. Revit lists NO TextNote in its owner view's m_deletion (rst_basic 2023: 229 of 229 vendor TextNotes occur only in their own records); the entry made a later delete of our note leave a dangling id there (q82)
        return nid
    def _register(self,like,nid):
        import genlib2
        g=self.g; self.reg=getattr(self,'reg',{}); self.reg.setdefault(like,[]).append(nid); known=set(g.e.m.ids)
        def comp(raw): return genlib2.apply_ops(raw,[o for o in genlib2.registry_update(raw,{k:v for k,v in self.reg.items()},known) if (o[1]-4)//8>=2])      # n==1 'lists' are per-element structures that merely contain the id (HVAC: corrupt model)
        if not os.environ.get('NOREG'): g.latest_edits=[('Latest',comp)]
    def _idl(self,buf,o,e,v):
        """ids of an id list field buf[o:e] (u32 count + W-byte ids), read from the bytes: the decoder's logged value v is cut at 60 chars (rvt_decode.py), so
        a regex over it loses ids past the 5th/6th entry (c3x-opusmoves 2026-11-23). Falls back to the text for spans that are not that layout."""
        import struct,re; W=self.g.W
        c=struct.unpack_from('<I',buf,o)[0] if e-o>=4 else -1
        if e-o==4+c*W: return [int.from_bytes(buf[o+4+j*W:o+4+(j+1)*W],'little') for j in range(c)]
        return [int(x) for x in re.findall(r'EID\((\d+)\)',str(v))]
    def _pkid(self,x):
        import struct
        return struct.pack('<I' if self.g.W==4 else '<Q',x)
    def _newrow(self,T,nid):
        """ElemTable row of a new element: 8-byte ids: id @0 and @20; 4-byte ids (28 B rows, before 2024): id @0 and @4; the generation triple is at @8 in both"""
        import struct
        W=self.g.W; r=bytearray(T['row']); r[0:W]=nid.to_bytes(W,'little')
        if W==8: r[20:28]=nid.to_bytes(self.g.W,'little')
        else: r[4:8]=nid.to_bytes(4,'little')
        if os.environ.get('TRIP')!='tmpl': struct.pack_into('<3I',r,8,*self._trip())      # TRIP=tmpl: keep the template row's own triple (the episode of the partition that holds the template)
        return bytes(r)
    def latest_partition(self,eid):
        """partition whose record of eid is the one Revit reads. An element can have records in several partitions; Revit reads the copy in the
        partition whose episode equals the element's OWN ElemTable row f1 (c3x-opusdiag, VM cases61/62/64/67 on 2025: f1 names the partition of the
        current copy). The old rule (partition with the highest most-common episode) picked the other copy for 3 ids of the 2023 Arch_Link_Model
        sample and 52 of the 2017 rst_basic sample (queue 26 survey): an edit there would patch a copy Revit does not read. Single record: that
        partition. Several or no partition carrying the row's f1 among its single-copy elements: ValueError (refuse, nothing written)."""
        import struct
        ps=list(dict.fromkeys(pn for pn,*_ in self.g.e.m.find(eid)))
        if len(ps)<=1: return ps[0] if ps else None
        et=self.g._et(); n=struct.unpack_from('<I',et,2)[0]; W=self.g.W
        S=min((s for s in (40,28,32,36,44) if 0<=len(et)-6-n*s<256),default=40 if W==8 else 28); po=self._part_of_rows(et,n,S)
        if getattr(self,'_lp_eps',None) is None:
            eps={}; own={}
            for k in range(n):
                i=int.from_bytes(et[6+S*k:6+S*k+W],'little'); f1=struct.unpack_from('<I',et,6+S*k+12)[0]; own[i]=f1
                if po[k] is not None and i not in self._multi: eps.setdefault(po[k],set()).add(f1)
            self._lp_eps=(eps,own)
        eps,own=self._lp_eps
        if eid not in own: raise ValueError('element %d has records in %s but no ElemTable row: refused'%(eid,', '.join(ps)))
        cand=[pn for pn in ps if own[eid] in eps.get(pn,())]
        if len(cand)!=1: raise ValueError('element %d has records in %s and its row episode %d names %s: copy Revit reads is ambiguous, refused'%(eid,', '.join(ps),own[eid],cand or 'no partition'))
        return cand[0]
    def _part_of_rows(self,et,n,S):
        """partition name of every ElemTable row (cached): header candidates per partition (numpy), id at i+4"""
        import struct,rvt_scan
        if getattr(self,'_por',None) is None or len(self._por)!=n:
            m=self.g.e.m; W=self.g.W; owner={}; self._multi=set()
            for pn,p in m.parts.items():
                for i in rvt_scan.header_candidates_tagged(p['joined'],m.idarr,W,m.etags):
                    _id=int.from_bytes(p['joined'][int(i)+4:int(i)+4+W],'little')
                    if owner.setdefault(_id,pn)!=pn: self._multi.add(_id)      # ids with headers in several partitions (latest_partition's episode sets skip them)
            self._por=[owner.get(int.from_bytes(et[6+S*k:6+S*k+W],'little')) for k in range(n)]
        return self._por
    def _trip(self):
        import struct
        g=self.g; et=g._et(); n=struct.unpack_from('<I',et,2)[0]
        if os.environ.get('TRIP')=='like' and getattr(self,'_likewall',None):      # c4x-rvtdiff 2026-11-08: reuse the triple (episodes) of an existing sibling element; the max-based triple names an episode (2026 Structural 1061, Site 953) that is NOT in Global/DocumentIncrementTable, and Revit 2026 refuses that file (CArchiveException 105); 2024 outputs that open have triples inside the table
            S0=min((s for s in (40,28,32,36,44) if 0<=len(et)-6-n*s<256),default=40 if g.W==8 else 28)
            for k in range(n):
                if int.from_bytes(et[6+S0*k:6+S0*k+g.W],'little')==self._likewall: return struct.unpack_from('<3I',et,6+S0*k+8)
        S=min((s for s in (40,28,32,36,44) if 0<=len(et)-6-n*s<256),default=40 if g.W==8 else 28)      # row stride: 40 B in 2024+, 28 B in the 2019 files
        rng=range(n)
        if g.pn and (g.W==8 or os.environ.get('TRIP_PART')) and len(g.e.m.parts)>1 and not os.environ.get('TRIP_GLOBAL'):      # 4-byte-id (pre-2024) files: the global maximum triple loads the copy (b0292 2022), the per-partition one does not      # multi-partition files: the triple is the episode of the partition the element goes into (b0623 P1 0x24a, P3 0x24b, P4 0x24c)
            po=self._part_of_rows(et,n,S); rng=[k for k in range(n) if po[k]==g.pn] or range(n)
            if not os.environ.get('TRIP'):      # most common triple of that partition's rows (max picks late-modified rows: P1 would get (0x24a,0x24c,0x24c) and the copy is not loaded)
                import collections
                t=collections.Counter(struct.unpack_from('<3I',et,6+S*k+8) for k in rng).most_common(1)[0][0]
                return tuple(x+int(os.environ.get('TRIPADD','0')) for x in t)
        best=max(rng,key=lambda k:(struct.unpack_from('<I',et,6+S*k+12)[0],struct.unpack_from('<I',et,6+S*k+8)[0]))
        ea,eb,_=struct.unpack_from('<3I',et,6+S*best+8); t=(eb,eb,eb) if os.environ.get('TRIP')=='same' else (ea,eb,eb)
        return tuple(x+int(os.environ.get('TRIPADD','0')) for x in t)      # TRIPADD=1: Revit's own save gave the new element the NEXT episode (gt_text: 0x251 -> 0x252)
    def _cover_type_id(self):
        """id of this project's first CoverType element (what Revit itself gives a new wall: lowest id), or 0xFFFFFFFFFFFFFFFF (no id) when the project has none; env COVER_ID overrides"""
        if os.environ.get('COVER_ID'): return int(os.environ['COVER_ID'])
        if getattr(self,'_covid',None) is not None: return self._covid
        import sys as _s
        for _p in ('~/src/rvt-ballet/tools','~/rvt-research/write-lab','~/rvt-research'):
            if _p not in _s.path: _s.path.append(_p)
        import struct, wledit, recwalk, rvt_diff as _R
        m=wledit.Editor(self.src).m; r=0xFFFFFFFFFFFFFFFF
        # fast path: only elements whose record tag is the CoverType class (byte search, seconds) instead of decoding every element (~20 min)
        _W=m.IDW; _tg={k+12 for k,c in enumerate(m.cls) if c['name']=='CoverType'}; _cand=set()
        for _p in m.parts.values():
            _b=_p['joined']
            for _t in _tg:
                _pat=struct.pack('<H',_t); _i=_b.find(_pat)
                while _i>=0:
                    for _o in (12+_W,8+_W):
                        _s=_i-_o
                        if _s>=0:
                            _e=int.from_bytes(_b[_s:_s+_W],'little')
                            if _e in m.ids and 0<_e<(1<<48): _cand.add(_e)
                    _i=_b.find(_pat,_i+1)
        for e in sorted(_cand):
            try: fl=_R.field_log(m,e)[2]
            except Exception: continue
            if any(k.startswith('CoverType.') for k,_v,_s2,_e in fl): r=e; break
        self._covid=r; return r
    def add_wall(self,p0,p1,height,level_id,level_z,type_id,phase_id,like_wall,year=int(os.environ.get('YEAR','2024')),width=None):
        """new straight wall: the writer's fitted wall template (Revit-made rosetta wall) with level/type/phase ids remapped to this project;
        registered in Global/Latest next to like_wall (an existing wall of the project)"""
        import struct,genlib,genlib2,rvtgen
        WL=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),'write-lab')+'/'
        import re as _re, cfb as _cfb
        try: _fy=int(_re.search(r'(20[12]\d)',bytes(_cfb.CFB(open(self.src,'rb').read()).streams()['BasicFileInfo'].data).decode('utf-16le','ignore')).group(1))
        except Exception: raise RuntimeError('add_wall: cannot read the Revit version of the file; refused')
        if _fy!=int(year): raise RuntimeError('add_wall: file is Revit %d but YEAR=%s (wall template is year specific); refused, set YEAR=%d'%(_fy,year,_fy))
        if _fy==2026 and not os.environ.get('RVT_ADD26_EXPERIMENT'): raise RuntimeError('add_wall: 2026 add-wall is refused by Revit 2026 on the original Structural sample (sev1 open); disabled, set RVT_ADD26_EXPERIMENT=1 for lab use only')
        wf,wid={2024:('files/kwalls60.rte',301553),2026:('files/kwalls60_26.rte',303689)}[year]; genlib.FITYEAR=year; genlib2.YEAR=year
        self._likewall=like_wall
        g=self.g; tw=(rvtgen.Gen(os.environ['WALLTPL'].split(':')[0]).template(int(os.environ['WALLTPL'].split(':')[1])) if os.environ.get('WALLTPL') else rvtgen.Gen(WL+wf).template(wid)); nid=g.nextid; g.nextid+=1      # WALLTPL=file:eid EXPERIMENT: use a Revit-made wall of the same project as the template
        T2old=0.32808398950131235
        if width is not None:      # the fitted record is a 200 mm wall: scale the half-thickness terms (coefficients of dx/dy equal to +-T2) and the outline
            import copy
            fit=genlib._wallfit(); self._fit0=copy.deepcopy(fit); genlib.T2=width/2
            for key in fit:
                if isinstance(fit[key],dict) and 'found' in fit[key]:
                    for o,(names,coef) in fit[key]['found'].items():
                        for k,(nm,c) in enumerate(zip(names,coef)):
                            if nm in ('dx','dy') and abs(abs(c)-T2old)<1e-6: coef[k]=(1 if c>0 else -1)*width/2
                            elif nm=='1' and abs(abs(c)-T2old)<1e-6: coef[k]=(1 if c>0 else -1)*width/2
                            elif nm=='1' and abs(abs(c)-2*T2old)<1e-6: coef[k]=(1 if c>0 else -1)*width
        if os.environ.get('WALLRAW'):      # EXPERIMENT (bisect): the Revit-made wall's own header/record/item bytes verbatim (same project, same id), only the ElemTable row is ours
            hd,_=genlib.hdr_ids(tw,nid,8); rec=bytes(tw['rec']); it=bytes(tw['item']); row=genlib._row(g,tw,nid,8,self._trip())
            _te=struct.unpack_from('<I',tw['row'],12)[0]; _ne=self._trip()[1]
            if _te!=_ne:      # restamp the donor wall's episode stamps (header) to this file's episode
                hd=bytearray(hd)
                for _o in range(len(hd)-3):
                    if struct.unpack_from('<I',hd,_o)[0]==_te: struct.pack_into('<I',hd,_o,_ne)
                hd=bytes(hd)
        else: hd,rec,it,row=genlib.make_wall(g,tw,nid,level_id,p0,p1,height,level_z,self._trip(),355)
        if width is not None:
            genlib.T2=T2old
            fit=genlib._wallfit()
            for key in self._fit0: fit[key]=self._fit0[key]
        if year==2026 and not os.environ.get('NOHDREP'):      # the header's 11 episode stamps are the template project's (0x209); Revit-made wall: header stamps == its ElemTable episode. Restamp to this file's episode (2026 only: 2024 path untouched)
            _tp=tw['row']; _te=struct.unpack_from('<I',_tp,12)[0]; _ne=self._trip()[1]; hd=bytearray(hd); _n=0
            for _o in range(len(hd)-3):
                if struct.unpack_from('<I',hd,_o)[0]==_te: struct.pack_into('<I',hd,_o,_ne); _n+=1
            hd=bytes(hd); assert _n==11, 'header episode stamps found: %d'%_n
        if (year==2026 or (year==2024 and (os.environ.get('RVT_HDRPAR_2024') or os.environ.get('RVTGEN_INPLACE')))) and not os.environ.get('NOHDRPAR'):      # c4x-rvtdiff 360/361: 2024 in-place layout derives header parents (VM PASS Structural + Electrical Revit-saved bases); non-in-place 2024 path unchanged      # ElementParents lists carried the template project's ids (level 355 does not exist here). Revit-made 2026 wall: deletion [0, type, cover, level, self]; regenOnly [1, GStyle 30]; appearance [30, type, level]
            _hl={n:(o,z) for n,o,z,_ in tw['hlog']}; hd=bytearray(hd); _q=lambda *v: struct.pack('<I',len(v))+b''.join(struct.pack('<Q',x) for x in v)
            _c=None if year==2024 else self._cover_type_id()
            # c3x-opusjudge 2026-11-23: DERIVE the parent lists for THIS project (the hard-coded 0 / GStyle 30 came from the rosetta
            # project: on Site 2026 the deletion parent 0 does not exist and Revit 2026 silently dropped the wall; 30 is the Level there).
            # Revit's own Site 2026 wall: deletion = sorted{level, created phase, type, cover type} + self; regenOnly = [wall GStyle];
            # appearance = sorted{level, GStyle, type}; GStyle = the like-wall's appearance parents minus its own level and type.
            if not os.environ.get('RVT_HDRPAR_ROSETTA'):
                import re as _re2
                _ids=set(self.g.e.m.ids); _lw=self.g.template(like_wall)
                _lwh={n:v for n,o,z,v in _lw['hlog']}; _lwr={n:v for n,s,z,v in _lw['log']}
                _e=lambda v: [int(x) for x in _re2.findall(r'EID\((\d+)\)',str(v))]
                _ap=[(o,z,v) for n,o,z,v in _lw['hlog'] if n=='ElementParents.m_appearanceParents']
                _gs=set(self._idl(_lw['hdr'],*_ap[0]) if _ap else [])-set(_e(_lwr.get('Element.m_assocLevelId','')))-set(_e(_lwr.get('VWall.m_WallAttributesId','')))
                if len(_gs)!=1: raise RuntimeError('add_wall: cannot derive the wall GStyle from like-wall %d appearance parents (%r); refused'%(like_wall,sorted(_gs)))
                _gs=_gs.pop(); _dl=sorted({level_id,phase_id,type_id} if year==2024 else {level_id,phase_id,type_id,_c})      # 2024 template header holds 3 parents + self (36 B): same length, cover type not in it
                _miss=[x for x in _dl+[_gs] if x not in _ids]
                if _miss: raise RuntimeError('add_wall: header parent id(s) %r are not elements of this file (Revit deletes a child with a missing deletion parent); refused'%_miss)
                _par=(('ElementParents.m_deletion',_q(*(_dl+[nid]))),('ElementParents.m_regenOnly',_q(_gs)),('ElementParents.m_appearanceParents',_q(*sorted({level_id,_gs,type_id}))))
            else: _par=(('ElementParents.m_deletion',_q(0,type_id,_c,level_id,nid)),('ElementParents.m_regenOnly',_q(30)),('ElementParents.m_appearanceParents',_q(30,type_id,level_id)))
            for _nm,_val in _par:
                _o,_z=_hl[_nm]; assert _z-_o==len(_val), (_nm,_z-_o,len(_val)); hd[_o:_z]=_val
            hd=bytes(hd)
        if year==2026 and not os.environ.get('NOHDRENT'):      # Revit-made 2026 wall has 12 regen-history entries: the template's 11 plus id 0xfff0b95e (between 0xfff0b5f0 and 0xfff0b961, same layout); length u32 at 8 +22, count u8 at 14 +1
            hd=bytearray(hd); _e=bytes(hd[18+22*4:18+22*5]); _k=struct.pack('<q',-0xf46a2)    # entry after the 5th (0xfff0b5f0); id -0xF46A2 = 0xFFFFFFFFFFF0B95E
            assert _e[:8]==struct.pack('<q',-(0x100000000-0xfff0b5f0)) and hd[14]==11, 'unexpected 2026 header layout'
            hd[18+22*5:18+22*5]=_k+_e[8:]; hd[14]=12; struct.pack_into('<I',hd,8,struct.unpack_from('<I',hd,8)[0]+22); hd=bytes(hd)
        _cov=self._cover_type_id()
        def remap(b):
            b=bytearray(b); genlib.rep(b,(1740).to_bytes(8,'little'),type_id.to_bytes(8,'little')); genlib.rep(b,genlib.PHASE_VISIBLE.to_bytes(8,'little'),phase_id.to_bytes(8,'little'))
            genlib.rep(b,(73984).to_bytes(8,'little'),_cov.to_bytes(8,'little'))      # template's CoverType id (rosetta project) does not exist here: 3 ParamValueElementId + 1 set entry dangled (Revit 2026 refused such a file)
            return bytes(b)
        if width is not None:       # leftover thickness constants of the 200 mm template (not covered by the fit)
            def wfix(b):
                b=bytearray(b)
                for o in range(len(b)-7):
                    v=struct.unpack_from('<d',b,o)[0]
                    if v==v:
                        if abs(v-2*T2old)<1e-7: struct.pack_into('<d',b,o,width)
                        elif abs(v-T2old)<1e-7: struct.pack_into('<d',b,o,width/2)
                return bytes(b)
            it=wfix(it); rec=wfix(rec); hd=wfix(hd)
        if year==2026 and os.environ.get('ITEMMAP'):      # EXPERIMENT: template item carries the rosetta project's GStyle 11856 / Material 25 / GStyle 31 (Revit-made wall in Snowdon Structural 2026: 13867 / 749 / 30). ITEMMAP='13867,749,30'
            _g,_m,_s=[int(x) for x in os.environ['ITEMMAP'].split(',')]; it=bytearray(it)
            for _o,_old,_new in [(o,11856,_g) for o in (184,214,244,274)]+[(o,25,_m) for o in (812,874,936,998,1060,1122)]+[(18,31,_s)]:
                assert struct.unpack_from('<Q',it,_o)[0]==_old, (_o,_old); struct.pack_into('<Q',it,_o,_new)
            it=bytes(it)
        hd=remap(hd); it=remap(it)
        # Location Line key ref: template has (0, 0.0) which no Revit wall has; Revit-made unflipped walls carry (2, +half thickness) (58 sample walls: sign follows m_isFlipped, 2026 Revit-made reference wall (2, 0.41667))
        _rb=bytearray(remap(rec))
        if len(_rb)>278 and struct.unpack_from('<d',_rb,194)[0]==0.0 and struct.unpack_from('<i',_rb,274)[0]==0 and not os.environ.get('NOKEYREF'):
            struct.pack_into('<d',_rb,194,(width/2) if width is not None else T2old); struct.pack_into('<i',_rb,274,2)
        rec=g.stamp(bytes(_rb)); it=genlib.restamp(it,self.g.W)
        g.new.append((hd,rec,it,nid)); g.rows.append(row)
        self._register(like_wall,nid)
        return nid
    def _clone_group(self,ids,drop,names=()):
        """clone the elements ids (a self-contained group, e.g. a sheet or a view with viewer/viewport/drawing) under new ids. drop: ids that the clones must not keep in
        header lists (placed viewports, annotations owned by the source). names: (field,new string) pairs replaced in the group's first record that has the field.
        Returns the list of new ids (same order)."""
        import struct,genlib,genlib2,re
        g=self.g; W=g.W; Ts=[self._tgen(i).template(i) for i in ids]
        selfvp=[t['tid'] for t in Ts if t['cls']=='Viewport']
        _nd=set(); nids=[]
        for _ in ids: nids.append(g.nextid); g.nextid+=1
        m=dict(zip(ids,nids)); dropb=[self._pkid(x) for x in drop]
        for t,nid in zip(Ts,nids):
            hdr=bytearray(genlib2.rep_many(t['hdr'],m,self.g.W)); rec=bytearray(genlib2.rep_many(t['rec'],m,self.g.W)); item=bytearray(genlib2.rep_many(t['item'],m,self.g.W))
            hl={n:(o,e) for n,o,e,_ in t['hlog']}
            for fld,(o,e) in sorted(hl.items(),key=lambda kv:-kv[1][0]):
                if fld.startswith('ElementParents.') and any(pb in hdr[o:e] for pb in dropb):
                    n=struct.unpack_from('<I',hdr,o)[0]; cur=[bytes(hdr[o+4+W*k:o+4+W*(k+1)]) for k in range(n)]; cur=[c for c in cur if c not in dropb]
                    hdr[o:e]=struct.pack('<I',len(cur))+b''.join(cur)
            struct.pack_into('<I',hdr,W,len(hdr)-W-4)
            rec[4:4+self.g.W]=nid.to_bytes(self.g.W,'little')
            L={n:(o,e) for n,o,e,_ in t['log']}
            todo=[(f,new) for f,new in names if f in L and f not in _nd]; _nd.update(f for f,_ in todo)      # c9x-rvtadd: name goes into the FIRST record with the field only (extended sheet group has a 2nd DBView)
            for fld,new in sorted(todo,key=lambda kv:-L[kv[0]][0]):
                o,e=L[fld]; rec[o:e]=_u16(new)
            if t['cls']=='DBDrawing':
                o,e=L['DBDrawing.m_viewports']; _mine=self._idl(t['rec'],o,e,{n:v for n,o_,e_,v in t['log']}['DBDrawing.m_viewports']); _sv=[v for v in selfvp if v in _mine] if len([1 for t_ in Ts if t_['cls']=='DBDrawing'])>1 else selfvp
                rec[o:e]=struct.pack('<I',len(_sv))+b''.join(self._pkid(m[v]) for v in _sv)
            for pb in dropb: assert rec.find(pb)<0,'dropped id still in %s record'%t['cls']
            rec=g.stamp(bytes(rec)); item=genlib.restamp(bytes(item),self.g.W)
            r=bytearray(self._newrow(t,nid))
            g.new.append((bytes(hdr),rec,item,nid)); g.rows.append(bytes(r)); self._register(t['tid'],nid)
        self.cloned=getattr(self,'cloned',{}); self.cloned_T=getattr(self,'cloned_T',{}); self.cloned[nids[0]]={t['cls']:n for t,n in zip(Ts,nids)}
        for t,n in zip(Ts,nids): self.cloned_T[n]=t
        return nids
    def _ent(self,eid,field):
        l=[l for l in self.g.e.trace(eid)[3] if l[1]==field][0]; return l[2],l[3],l[2]
    def _grp(self,eid):
        """class -> id of the structural group of a view/sheet: cloned in this run, or found in the cascade of an existing one"""
        if eid in self.cloned: return self.cloned[eid]
        gr={self.g.e.trace(eid)[2]['class']:eid}
        for i in sorted(self.cascade(eid)): gr.setdefault(self.g.e.trace(i)[2]['class'],i)
        return gr
    def set_crop(self,view,x0,y0,x1,y1,active=True):
        """crop region of an existing view (plan: viewer's BoundedSpace offsets in the view frame: [xmax,xmin],[ymax,ymin]); active switches Crop View on (bound flags + viewerFlags bits)"""
        v=self._grp(view)['Viewer']; z=self._ent(v,'BoundedSpace.m_boundOffset'); import struct
        zo=struct.unpack_from('<2d',self.g.bj,z[0]+32)
        self.set_field(v,'BoundedSpace.m_boundOffset',(x1,x0,y1,y0)+zo,'<6d')
        if active:
            self.set_field(v,'BoundedSpace.m_boundActive',(1,1,1,1,0,0),'<6B')
            fl=struct.unpack_from('<H',self.g.bj,self._ent(v,'Viewer.m_viewerFlags')[0])[0]; self.set_field(v,'Viewer.m_viewerFlags',fl|3,'<H')
    def cloned_ids(self): return {t[3] for t in self.g.new}
    ex_hdr={}; cloned={}; cloned_T={}
    def _hlog(self,hdr):
        """decode the field log of header bytes (offsets relative to hdr)"""
        e=self.g.e; e.m.dec.log=[]; e.m.dec.trace=True; buf=b'\0\0\0\0'+bytes(hdr); e.m.dec.record(buf,0,True)
        return [(l[1],l[2]-4,l[3]-4,l[4]) for l in e.m.dec.log]
    def _new_idx(self,nid): return [k for k,t in enumerate(self.g.new) if t[3]==nid][0]
    def _hdr_add(self,nid,adds):
        import genlib2
        if os.environ.get('SKIP_HDRADD'): return      # bisect knob
        if nid not in self.cloned_ids():       # existing element: header rewritten once at save
            T=self._tgen(nid).template(nid); cur=self.ex_hdr.get(nid,T['hdr']); self.ex_hdr[nid]=genlib2.hdr_list_add(cur,self._hlog(cur),adds,self.g.W); return
        k=self._new_idx(nid); hd,rec,it,_=self.g.new[k]; self.g.new[k]=(genlib2.hdr_list_add(hd,self._hlog(hd),adds,self.g.W),rec,it,nid)
    def place_viewport(self,tvp,view,sheet,x=None,y=None,detail='1'):
        """new Viewport placing `view` on `sheet` (both created in this save by add_view/add_sheet), a clone of the placed viewport tvp of the project (same scale/offset
        unless x,y given). Updates plan view (m_sheetViewportElemId, regenOnly), viewer, sheet and drawing (viewport list, deletion list)."""
        import struct,re,genlib,genlib2
        g=self.g; W=g.W; T=self._tgen(tvp).template(tvp); L={n:(o,e,v) for n,o,e,v in T['log']}; ids=lambda n: int(re.search(r'(\d+)',str(L[n][2])).group(1))
        tplan,tsheet,tdraw=ids('Viewport.m_dbViewId'),ids('Element.m_ownerDBViewId'),ids('Viewport.m_dbDrawingId')
        tviewer=[x_ for x_ in self._idl(T['hdr'],*[(o,e,v) for n,o,e,v in T['hlog'] if n=='ElementParents.m_regenOnly'][0]) if self.g.e.trace(x_)[2]['class']=='Viewer' and any(l[1]=='Viewer.m_dbViewId' and ('EID(%d)'%tplan) in str(l[4]) for l in self.g.e.trace(x_)[3])]
        if not tviewer:      # neither the viewport header nor the plan view's cascade names the viewer in some real files: look for the Viewer element that points at the plan view (ids are allocated close together)
            for cand in list(range(tplan-8,tplan+120)):
                try:
                    tt=self._tgen(cand).g.e.trace(cand) if False else self.g.e.trace(cand)
                except Exception: continue
                if tt[2]['class']=='Viewer' and any(l[1]=='Viewer.m_dbViewId' and ('EID(%d)'%tplan) in str(l[4]) for l in tt[3]): tviewer=[cand]; break
        tviewer=(tviewer or [self._grp(tplan)['Viewer']])[0]
        vg=self._grp(view); sg=self._grp(sheet); nid=g.nextid; g.nextid+=1
        m={tvp:nid,tplan:view,tsheet:sheet,tdraw:sg['DBDrawing'],tviewer:vg['Viewer']}
        hdr=bytes(genlib2.rep_many(T['hdr'],m,self.g.W)); rec=bytearray(genlib2.rep_many(T['rec'],m,self.g.W)); item=bytearray(genlib2.rep_many(T['item'],m,self.g.W)); rec[4:4+self.g.W]=nid.to_bytes(self.g.W,'little')
        if x is not None:
            o=L['Viewport.m_offset'][0]; ox,oy,_=struct.unpack_from('<3d',rec,o); struct.pack_into('<3d',rec,o,x,y,0.0)
            o=L['Viewport.m_labelOrigin'][0]; lx,ly,lz=struct.unpack_from('<3d',rec,o); struct.pack_into('<3d',rec,o,lx+x-ox,ly+y-oy,lz)
        o,e,_=L['Viewport.m_detailNumber']; rec[o:e]=_u16(detail)
        rec=g.stamp(bytes(rec)); item=genlib.restamp(bytes(item),self.g.W)
        r=bytearray(self._newrow(T,nid))
        g.new.append((hdr,rec,item,nid)); g.rows.append(bytes(r)); self._register(tvp,nid)
        self._hdr_add(view,{'ElementParents.m_regenOnly':[sheet]}); self._hdr_add(vg['Viewer'],{'ElementParents.m_regenOnly':[sheet,nid]})
        self._hdr_add(sheet,{'ElementParents.m_regenOnly':[view,nid]}); self._hdr_add(sg['DBDrawing'],{'ElementParents.m_deletion':[nid]})
        # plan record: DBView.m_sheetViewportElemId; drawing record: viewport list
        if view in self.cloned:
            k=self._new_idx(view); hd,rc,it,_=g.new[k]; Tv=self.cloned_T[view]; lg={n:(o,e) for n,o,e,_ in Tv['log']}; o=lg['DBView.m_sheetViewportElemId'][0]; o+=(len(rc)-len(Tv['rec'])) if o>=lg['DBView.m_viewName'][1] else 0; rc=bytearray(rc); assert rc[o:o+8]==b'\xff'*8; rc[o:o+8]=nid.to_bytes(self.g.W,'little'); g.new[k]=(hd,g.stamp(bytes(rc)),it,view)
        else:
            assert g.bj[self._ent(view,'DBView.m_sheetViewportElemId')[2]:][:8]==b'\xff'*8,'view is already placed on a sheet'
            self.set_field(view,'DBView.m_sheetViewportElemId',nid.to_bytes(self.g.W,'little'),'%ds'%self.g.W)
        if sheet in self.cloned:
            k=self._new_idx(sg['DBDrawing']); hd,rc,it,dn=g.new[k]; Td=self.cloned_T[dn]; lg={n:(o,e) for n,o,e,_ in Td['log']}; o=lg['DBDrawing.m_viewports'][0]; rc=bytearray(rc); n=struct.unpack_from('<I',rc,o)[0]; e=o+4+8*n
            rc[o:e]=struct.pack('<I',n+1)+bytes(rc[o+4:e])+nid.to_bytes(self.g.W,'little'); g.new[k]=(hd,g.stamp(bytes(rc)),it,dn)
        else:
            d=sg['DBDrawing']; o,e,_=self._ent(d,'DBDrawing.m_viewports'); n=struct.unpack_from('<I',g.bj,o)[0]
            self._rec_edit(d,[(o,e-o,struct.pack('<I',n+1)+bytes(g.bj[o+4:e])+nid.to_bytes(self.g.W,'little'))])
        return nid
    def _placed(self,Ts):
        import re
        dd=[t for t in Ts if t['cls']=='DBDrawing']
        if not dd: return []
        _vp=[(o,e,v) for n,o,e,v in dd[0]['log'] if n=='DBDrawing.m_viewports'][0]; lst=self._idl(dd[0]['rec'],*_vp)
        selfvp=[t['tid'] for t in Ts if t['cls']=='Viewport']; return [x for x in lst if x not in selfvp]
    SHEET_SEQ=('Viewer','Viewport','DBDrawing','SketchPlane','FamilyInstance')
    def _sheet_group(self,sheet_id,grp=6):
        """[sheet, Viewer, self-Viewport, DBDrawing, SketchPlane, TitleBlock]: the consecutive ids of a sheet created by Revit when they have those classes, else (ids scattered in real projects)
        the lowest-id element of each class in the sheet's cascade"""
        t=self.g.e.trace
        ids=list(range(sheet_id,sheet_id+grp))
        try:
            if [t(i)[2]['class'] for i in ids[1:]]==list(self.SHEET_SEQ): return ids
        except Exception: pass
        cas=sorted(i for i in self.cascade(sheet_id) if i!=sheet_id); byc={}
        for i in cas: byc.setdefault(t(i)[2]['class'],[]).append(i)
        out=[sheet_id]
        for c in self.SHEET_SEQ:
            assert byc.get(c),'sheet %d: no %s in its cascade'%(sheet_id,c)
            out.append(byc[c][0])
        return out
    def _revsched_group(self,sheet_id,base):
        t=self.g.e.trace; cas=sorted(i for i in self.cascade(sheet_id) if i not in base); byc={}
        for i in cas: byc.setdefault(t(i)[2]['class'],[]).append(i)
        si=byc['ScheduleInstance'][0]; assert t(si-4)[2]['class']=='DBViewSchedule' and [t(si-4+k)[2]['class'] for k in (1,2,3)]==['Viewer','Viewport','DBDrawing'],'revision schedule group not consecutive'
        sty=[i for i in cas if t(i)[2]['class'] in ('FontElem','CategoryElem','GStyleElem')]; assert len(sty)==4,sty
        return list(range(si-4,si+1))+sty
    def add_sheet(self,sheet_id,number,name,grp=6):
        """new EMPTY sheet = clone of the 6-element group [ViewSheet,Viewer,self-Viewport,DBDrawing,SketchPlane,TitleBlock] that starts at sheet_id (an existing sheet of the
        project, ids consecutive), the placed viewports are dropped from the clone (DBDrawing list, header deletion lists), number/name replaced. Returns the new sheet id."""
        if not os.environ.get('RVT_SHEET_ADD_EXPERIMENT'): raise SystemExit('REFUSED: sheet ADD output is CorruptModel in Revit 2024 on Revit-saved projects (Snowdon Structural, clones of S100 and S001, c9x-rvtadd 2026-11-11); only verified on write-lab seed scenes. Set RVT_SHEET_ADD_EXPERIMENT=1 to build anyway (experiment, never for real files)')
        ids=self._sheet_group(sheet_id,grp)
        if os.environ.get('RVT_SHEET_REVSCHED'): ids=ids+self._revsched_group(sheet_id,ids)      # c9x-rvtadd: Revit also creates the revision-schedule group of the title block
        Ts=[self._tgen(i).template(i) for i in ids]
        return self._clone_group(ids,self._placed(Ts),(('DBViewDrafting.m_sheetNumber',number),('DBView.m_viewName',name)))[0]
    VIEW_CLASSES=('ExtentElem','Viewer','SunAndShadowSettings','SunAnnotationElem','Viewport','DBDrawing','SketchGrid','SketchPlane')
    def add_view(self,view_id,name):
        """new empty view = clone of view_id with its structural group (crop extent, viewer, sun settings, self viewport, drawing, sketch grid/plane); annotations, dimensions,
        tags, sections owned by the source are not cloned (dropped from the header lists). The source must not be placed on a sheet. Returns the new view id."""
        cas=self.cascade(view_id); _vc=tuple(os.environ['AV_KEEP'].split('+')) if os.environ.get('AV_KEEP') else self.VIEW_CLASSES      # AV_KEEP: bisect knob, classes of the view's group that are cloned (the rest is dropped like annotations)
        ids=[view_id]+[i for i in sorted(cas) if i!=view_id and self.g.e.trace(i)[2]['class'] in _vc]
        Ts=[self._tgen(i).template(i) for i in ids]; assert not self._placed(Ts),'source view is placed on a sheet'
        return self._clone_group(ids,[i for i in cas if i not in ids],(('DBView.m_viewName',name),))[0]
    def clone_raw(self,tid):
        """mechanics test: byte-copy of element tid under a new id (no geometry change)"""
        import genlib,genlib2
        g=self.g; T=g.template(tid); nid=g.nextid; g.nextid+=1; m={tid:nid}
        hd=bytes(genlib2.rep_many(T['hdr'],m,self.g.W)); rec=bytearray(genlib2.rep_many(T['rec'],m,self.g.W)); rec[4:4+self.g.W]=nid.to_bytes(self.g.W,'little'); rec=g.stamp(bytes(rec)); it=genlib.restamp(bytes(genlib2.rep_many(T["item"],m,self.g.W)),self.g.W)
        r=bytearray(self._newrow(T,nid))
        g.new.append((hd,rec,it,nid)); g.rows.append(bytes(r)); return nid
    def save(self,dst):
        for _k in ('HDR_SKIP','REC_SKIP','ITEM_SKIP'):
            if not os.environ.get(_k): os.environ[_k]='1' if sum(1 for _n in self.g.e.m.parts if _n.startswith('Partitions/'))>1 else '0'      # single-partition: skip 0 = Revit-PASS bytes (c3x-rvtadd 2026-11-08, HVAC 2024 a1 vs hvac_e); index 0 of the header/record/item lists is special in real projects (corrupt model); Revit puts new elements after the first few
        for _e,_h in self.ex_hdr.items(): self.g.replace_existing(_e,hdr=_h)
        if os.environ.get('SKIPET'): self.g.skip_elemtable=True
        self.g.commit(dst)
if __name__=='__main__':
    src,dst=sys.argv[1:3]
    if not os.environ.get('RVTEDIT_DAMAGED_FORCE'):      # c1x-rvtadd: a damaged input (bad gzip member / ECC page) was edited and 'saved' as if fine; refuse before any work
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)) + '/..')
        import rvt_scan as _S0, rvt2text as _T0, rvt_entities as _E0
        _o0 = _S0.load(src)[0]; _bd0 = {}
        for _pn0 in ['/'.join(e) for e in _o0.listdir(streams=True)]:
            if _pn0.startswith('Partitions/'):
                _n0 = _T0.damaged_members(_o0.openstream(_pn0).read())
                if _n0: _bd0[_pn0] = _n0
        _ec0 = _E0.ecc_bad_pages(_o0)
        if _bd0 or _ec0: sys.stderr.write('REFUSED: input file is damaged (gzip members %s, ECC-bad pages %d); nothing written\n' % (_bd0, len(_ec0))); sys.exit(2)
    if os.path.exists(dst) and os.path.exists(src) and (os.path.samefile(src,dst) or os.stat(dst).st_nlink>1) and not os.environ.get('RVTEDIT_ALLOW_LINKED'): sys.stderr.write('REFUSED: output is the input file or a hard link (would change the original in place)\n'); sys.exit(3)
    if any(o.split(':')[0] in ('cp','aw','as','av','pv','at','tn') for o in sys.argv[3:]) and not os.environ.get('RVT_ADD_WORKSHARED_FORCE'):      # c3x-rvtadd: ADD ops on a workshared model would lack worksets/central bookkeeping
        sys.path.insert(0,os.path.expanduser('~/src/rvt-ballet'))
        from rvtballet.save import worksharing_state as _wsf
        _ws=_wsf(open(src,'rb').read())
        if not (_ws or '').startswith('Not enabled'): sys.stderr.write('REFUSED: Worksharing state is %r (not "Not enabled"): ADD ops would create elements without worksets\n'%(_ws,)); sys.exit(5)
    if os.path.exists(dst) and not os.access(dst,os.W_OK) and not os.environ.get('RVTEDIT_FORCE_RO'):      # never overwrite a read-only target (rename would succeed silently); never chmod it either
        sys.stderr.write('refusing to overwrite read-only target %s (clear the read-only attribute yourself, or save under another name)\n'%dst); sys.exit(3)
    _nm=[(_o.split(':')[0],_o.split(':')[1:]) for _o in sys.argv[3:] if _o.split(':')[0] in ('av','rv','as')]
    if _nm:      # view/sheet names: Revit refuses \\ : { } [ ] | ; < > ? ` ~ and empty names, and view names / sheet numbers must be unique (a duplicate is written without complaint here and Revit then audits or renames it)
        _bad=set('\\:{}[]|;<>?`~')
        _news=[(k_,(a_[1] if k_=='av' else a_[2] if k_=='rv' else a_[1])) for k_,a_ in _nm]
        for k_,n_ in _news:
            if not n_.strip() or any(c in _bad for c in n_) or any(ord(c)<32 for c in n_): sys.stderr.write('REFUSED: %s name %r is empty or has characters Revit forbids\n'%(k_,n_)); sys.exit(4)
        if len({n_.lower() for k_,n_ in _news if k_!='as'})<len([1 for k_,n_ in _news if k_!='as']): sys.stderr.write('REFUSED: the same new view name twice in one save\n'); sys.exit(4)
        _e0=Edit(src); _ex_v=set(); _ex_s=set()
        _hit=False
        try:
            sys.path.insert(0,os.path.expanduser('~/src/rvt-ballet')); from rvtballet import reader as _rd
            for _k2 in _rd.load(src)['recs']:
                if _k2[1].startswith('DBView') and _k2[1]!='DBViewType' and _k2[0]:
                    import struct as _st
                    _pn=_e0.latest_partition(_k2[0]); os.environ['PART']=_pn or ''
                    _tr=_e0.g.e.trace(_k2[0]); _j=_e0.g.e.m.parts[_pn or _tr[0]]['joined']
                    for _l in _tr[3]:
                        if _l[1] in ('DBView.m_viewName','DBViewDrafting.m_sheetNumber'):
                            _n=_st.unpack_from('<I',_j,_l[2])[0]; _t=bytes(_j[_l[2]+4:_l[2]+4+2*_n]).decode('utf-16le','replace')
                            if _t: (_ex_v if _l[1]=='DBView.m_viewName' else _ex_s).add(_t.lower())
            _hit=True
        except Exception as _x: sys.stderr.write('note: could not list existing view names (%s); duplicate check skipped\n'%type(_x).__name__)
        for k_,a_ in _nm:
            if k_=='av' and a_[1].lower() in _ex_v: sys.stderr.write('REFUSED: a view named %r already exists\n'%a_[1]); sys.exit(4)
            if k_=='rv' and a_[2].lower() in _ex_v and a_[2].lower()!=a_[1].lower(): sys.stderr.write('REFUSED: a view named %r already exists\n'%a_[2]); sys.exit(4)
            if k_=='as' and (a_[1].lower() in _ex_s or a_[2].lower() in _ex_v and False): sys.stderr.write('REFUSED: a sheet numbered %r already exists\n'%a_[1]); sys.exit(4)
    import math      # argument sanity: NaN / inf are never written into a model (Revit loads them as corrupt geometry); absurd offsets (> 1e6 ft = 190 miles, Revit's own limit is ~20 miles) need RVTEDIT_ALLOW_FAR=1
    _NUM={'mv':(2,3,4),'cp':(2,3,4),'mvd':(2,3),'mva':(2,3),'tn':(2,3),'at':(3,4),'vpo':(2,3),'crop':(2,3,4,5),'aw':(1,2,3,4,5,7),'rot':(2,),'dbl':(3,)}      # indices into op.split(':'): numeric arguments only (text arguments such as a note reading "nan" stay legal)
    _FAR={'mv','cp','mvd','mva','tn','at','vpo','crop','aw'}
    for _o in sys.argv[3:]:
        _p=_o.split(':'); _k=_p[0]
        if len(_o)>4096 and not os.environ.get('RVTEDIT_ALLOW_LONG'): sys.stderr.write('refusing op %s: argument text is %d characters (limit 4096; read-back verified up to 3000; RVTEDIT_ALLOW_LONG=1 to force)\n'%(_k,len(_o))); sys.exit(4)
        for _i in _NUM.get(_k,()):
            if _i>=len(_p): continue
            try: _f=float(_p[_i])
            except ValueError: sys.stderr.write('refusing op %s: argument %d (%r) is not a number\n'%(_k,_i,_p[_i])); sys.exit(4)
            if not math.isfinite(_f): sys.stderr.write('refusing op %s: non-finite number %r in argument %d\n'%(_k,_p[_i],_i)); sys.exit(4)
            if _k in _FAR and abs(_f)>1e6 and not os.environ.get('RVTEDIT_ALLOW_FAR'): sys.stderr.write('refusing op %s: %r is beyond 1e6 ft (RVTEDIT_ALLOW_FAR=1 to force)\n'%(_k,_p[_i])); sys.exit(4)
    _mv={}; _ops2=[]      # several mv on one element in one save do not compose (each is computed from the original record and their byte spans overlap): sum them into one mv at the position of the first
    for _o in sys.argv[3:]:
        _p=_o.split(':')
        if _p[0]=='mv' and len(_p)>=4:
            _e=int(_p[1]); _d=[float(_p[2]),float(_p[3]),float(_p[4]) if len(_p)>4 else 0.0]
            if _e in _mv: _t=_mv[_e]; _t[0]+=_d[0]; _t[1]+=_d[1]; _t[2]+=_d[2]; continue
            _mv[_e]=_d; _ops2.append(('mv',_e))
        else: _ops2.append(_o)
    if _mv: sys.argv[3:]=[('mv:%d:%r:%r:%r'%(o[1],_mv[o[1]][0],_mv[o[1]][1],_mv[o[1]][2]) if isinstance(o,tuple) else o) for o in _ops2]
    _final=dst; dst=_final+'.part%d'%os.getpid()      # atomic save: all work (and the gate) happens on a sibling temp file; the target (possibly the source itself) is replaced only after 'gate ok'
    import atexit; atexit.register(lambda _t=dst: os.path.exists(_t) and os.remove(_t))
    if not os.environ.get('RVTEDIT_NOLAYER'):      # several geometric ops (mv/rot) on ONE element: each op is computed from the original record, so they do not compose in one save (mv+rot, rot+mv, rot+rot differ from chained saves, mx/compose_check.py): run them as sequential passes, one geometric op per element and pass
        _seen={}; _layers={}
        for _o in sys.argv[3:]:
            _p=_o.split(':')
            if _p[0] in ('mv','rot') and len(_p)>1 and _p[1].lstrip('-').isdigit():
                _l=_seen.get(_p[1],0); _seen[_p[1]]=_l+1
            else: _l=0
            _layers.setdefault(_l,[]).append(_o)
        if len(_layers)>1:
            import subprocess,tempfile
            _cur=src; _lk=sorted(_layers); _tmp=[]
            for _n,_l in enumerate(_lk):
                _out=dst if _n==len(_lk)-1 else tempfile.mktemp(suffix='.rvt',dir=os.path.dirname(os.path.abspath(dst)) or '.')
                _r=subprocess.run([sys.executable,os.path.abspath(__file__),_cur,_out]+_layers[_l],env=dict(os.environ,RVTEDIT_NOLAYER='1',RVTEDIT_GATE='0'),capture_output=True,text=True)
                sys.stdout.write(_r.stdout)
                if _cur!=src and os.path.exists(_cur): os.remove(_cur)
                if _r.returncode!=0 or not os.path.exists(_out):
                    sys.stderr.write(_r.stderr); [os.remove(t) for t in _tmp if os.path.exists(t)]; sys.exit(_r.returncode or 1)
                _tmp.append(_out); _cur=_out
            _gate=os.environ.get('RVTEDIT_GATE','0')
            if _gate!='0':
                import selfcheck
                _pr=selfcheck.check(src,dst,None,None) or _verify_declared(dst,sys.argv[3:],None,None,src)
                if _pr: os.remove(dst); print('GATE FAIL (output removed):'); [print('  '+x) for x in _pr]; sys.exit(2)
                print('gate ok')
            os.replace(dst,_final); print('saved (%d layered passes)'%len(_lk)); sys.exit(0)
    if not os.environ.get('PART') and not os.environ.get('PARTSET') and not os.environ.get('RVTEDIT_NOSPLIT'):
        # ops on elements that live in DIFFERENT partitions of a multi-partition file cannot share one save (one partition per Gen): run them as sequential passes,
        # each pass reading the previous output (same result as an edit chain); the gate (if on) runs on the last pass against the original source
        _NEW=('cp','aw','as','av','pv','at','tn')
        _ops=sys.argv[3:]
        if len(_ops)>1:
            _e0=Edit(src); _grp={}
            if len(_e0.g.e.m.parts)>1:
                for _o in _ops:
                    _k=_o.split(':')
                    try: _pn='NEW' if _k[0] in _NEW else (_e0.latest_partition(int(_k[1].split(',')[0])) or _e0.g.e.trace(int(_k[1].split(',')[0]))[0])
                    except Exception: _pn='?'
                    _grp.setdefault(_pn,[]).append(_o)
            del _e0
            if len(_grp)>1:
                import subprocess,tempfile
                _cur=src; _tmps=[]; _gate=os.environ.get('RVTEDIT_GATE','0')
                _order=list(_grp.items())
                for _n,(_pn,_g) in enumerate(_order):
                    _last=_n==len(_order)-1; _out=dst if _last else tempfile.mktemp(suffix='.rvt',dir=os.path.dirname(os.path.abspath(dst)) or '.')
                    _env=dict(os.environ,RVTEDIT_NOSPLIT='1',RVTEDIT_GATE='0')
                    _r=subprocess.run([sys.executable,os.path.abspath(__file__),_cur,_out]+_g,env=_env,capture_output=True,text=True)
                    sys.stdout.write(_r.stdout)
                    if _r.returncode!=0 or not os.path.exists(_out):
                        sys.stderr.write(_r.stderr); [os.remove(t) for t in _tmps if os.path.exists(t)]; sys.exit(_r.returncode or 1)
                    if _cur!=src and os.path.exists(_cur): os.remove(_cur)
                    _cur=_out
                if _gate!='0':
                    import selfcheck
                    _pr=selfcheck.check(src,dst,None,None)
                    if _pr: os.remove(dst); print('GATE FAIL (output removed):'); [print('  '+x) for x in _pr]; sys.exit(2)
                    print('gate ok')
                os.replace(dst,_final)
                print('saved (%d passes: %s)'%(len(_order),', '.join(str(k) for k,_ in _order))); sys.exit(0)
    if not os.environ.get('PART') and any(o.split(':')[0] in ('cp','aw','as','av','pv','at','tn') for o in sys.argv[3:]):
        import cfb       # multi-partition files: new elements must go into the LAST partition (Electrical 2026 / Site 2024 experiments)
        _ps=sorted((n for n in cfb.CFB(open(src,'rb').read()).streams() if n.startswith('Partitions/')),key=lambda n:int(n.split('/')[1]))
        _big=[n for n in _ps if len(cfb.CFB(open(src,'rb').read()).streams()[n].data)>20000] if len(_ps)>1 else _ps
        os.environ['PART']=(_big or _ps)[-1]      # the last partition can be a tiny stub without the serialized dummy item that anchors new zone items (Site 2026, 2022 multi-partition files)
        if len(_ps)>1 and not os.environ.get('RVT_ADD_EMPTYPART_OK'):      # c1x-opusjudge 2026-11-22: Electrical 2026 original (4 partitions): every ElemTable row belongs to Partitions/38 or 39, the rule above picked 41 (owns NO element), and Revit 2026 opened the output and silently dropped the new wall (VM); never write a new element into a partition that holds no element records
            import struct; _e0=Edit(src); _et=_e0.g._et(); _n=struct.unpack_from('<I',_et,2)[0]
            _S=min((s for s in (40,28,32,36,44) if 0<=len(_et)-6-_n*s<256),default=40 if _e0.g.W==8 else 28)
            _own=sorted({q for q in _e0._part_of_rows(_et,_n,_S) if q},key=lambda q:int(q.split('/')[1])); del _e0
            if os.environ['PART'] not in _own and os.environ.get('RVT_ADD_EMPTYPART_REFUSE')!='1':      # c3x-opusjudge 2026-11-22 (Revit 2026 judge1 p39 PASS): put the row where the copied element's row is (Electrical 2026 like-wall 1592530 -> Partitions/39), else the last partition that owns rows
                _like=None
                for _o in sys.argv[3:]:
                    _f=_o.split(':')
                    try: _like=int(_f[10]) if _f[0]=='aw' and len(_f)>10 else (int(_f[1]) if _f[0]=='cp' else None)
                    except ValueError: _like=None
                    if _like: break
                _e0=Edit(src); _lp=None
                if _like:
                    for _k,_q in enumerate(_e0._part_of_rows(_et,_n,_S)):
                        if int.from_bytes(_et[6+_S*_k:6+_S*_k+_e0.g.W],'little')==_like: _lp=_q; break
                del _e0
                print('ADD target %s owns no element rows: using %s (%s)'%(os.environ['PART'],_lp if _lp in _own else _own[-1],'like-element %d partition'%_like if _lp in _own else 'last partition with rows'))
                os.environ['PART']=_lp if _lp in _own else _own[-1]
            if os.environ['PART'] not in _own:
                os.environ.pop('PART',None); sys.exit('REFUSED: the new element would go into %s, which holds no element records (ElemTable rows are only in %s); Revit loads such a file but silently drops the element; nothing written (set PART= to a partition that owns elements, lab only)'%((_big or _ps)[-1],', '.join(_own) or 'none'))
    _EX=('rt','tpv','ct','mvg','crop','str','fld','vpo','mva','asp','rl','rv','dbl','int','mv','rot','mvd','delf','dele','del','vtpl','vds','hide','ovr','ovx','hidecat','catovr','vt','upl','delv','dels')
    if not os.environ.get('PART') and not os.environ.get('PARTSET'):      # existing-element edits must run in the partition that owns the element
        _x=[o.split(':') for o in sys.argv[3:] if o.split(':')[0] in _EX]
        if _x and not any(o.split(':')[0] in ('cp','aw','as','av','pv','at','tn') for o in sys.argv[3:]):
            _e0=Edit(src)
            try: os.environ['PART']=_e0.latest_partition(int(_x[0][1].split(',')[0])) or _e0.g.e.trace(int(_x[0][1].split(',')[0]))[0]
            except Exception: pass
            del _e0
    ed=Edit(src)
    _auto=not os.environ.get('PARTSET')
    if _auto and os.environ.get('PART') and any(o.split(':')[0] in ('as','av','pv','at','tn','crop') for o in sys.argv[3:]):
        # view/sheet ops: new elements go into the partition that holds the edited view/sheet (their existing records are patched in the same save); Electrical 2026 has them in 39 of 38..41
        _o=[o.split(':') for o in sys.argv[3:] if o.split(':')[0] in ('as','av','pv','at','tn','crop')][0]
        try: _pn=ed.latest_partition(int(_o[1])) or ed.g.e.trace(int(_o[1]))[0]      # newest record of a duplicated element
        except Exception: _pn=ed.g.pn
        if _o[0]=='pv' and (_o[2].isdigit() or _o[3].isdigit()): _pn=ed.g.e.trace(int(_o[2]) if _o[2].isdigit() else int(_o[3]))[0]
        if _pn!=ed.g.pn: os.environ['PART']=_pn; ed=Edit(src)
    for o in sys.argv[3:]:
        k,*a=o.split(':')
        if k=='str': print(ed.set_string(int(a[0]),a[1],a[2]))
        elif k=='fld': ed.set_field(int(a[0]),a[1],float(a[2]) if a[3]=='d' else int(a[2]),'<d' if a[3]=='d' else '<'+a[3])
        elif k=='vpo': ed.set_field(int(a[0]),'Viewport.m_offset',(float(a[1]),float(a[2]),0.0),'<3d')
        elif k=='mva': print(ed.move_annotation(int(a[0]),float(a[1]),float(a[2])))
        elif k=='asp': ed.add_string_param(int(a[0]),{'Mark':-1001203,'Comments':-1010106}.get(a[1]) or int(a[1]),a[2])
        elif k=='rl': ed.rename_level(int(a[0]),a[1],a[2])
        elif k=='rv': ed.rename_view(int(a[0]),a[1],a[2])
        elif k=='dbl': ed.set_num(int(a[0]),int(a[1]),float(a[2]))
        elif k=='aw': print('new wall',ed.add_wall((float(a[0]),float(a[1])),(float(a[2]),float(a[3])),float(a[4]),int(a[5]),float(a[6]),int(a[7]),int(a[8]),int(a[9]),width=(float(a[10]) if len(a)>10 else None)))
        elif k=='cl': print('clone',ed.clone_raw(int(a[0])))
        elif k=='rt': ed.rename_type(int(a[0]),a[1],a[2])
        elif k=='tpv': ed.set_type_param(int(a[0]),int(a[1]),float(a[2]))
        elif k=='ct': ed.set_field(int(a[0]),'FamilyInstance.m_masterSymbolId',int(a[1]),'<Q'); ed.set_field(int(a[0]),'InstInfoBase.m_symbolId',int(a[2]),'<Q')      # change type: new symbol + the instance-symbol element of the new type (the m_symbolId of any instance already using it)
        elif k=='mvg': print(ed.move_group(int(a[0]),float(a[1]),float(a[2]),float(a[3]) if len(a)>3 else 0.0))
        elif k=='cpg': print('group copy',ed.add_group_copy(int(a[0]),float(a[1]),float(a[2]),float(a[3]) if len(a)>3 else 0.0))
        elif k=='cp' and not os.environ.get('RVTEDIT_COPY_FORCE') and [d for d in ed.dependents(int(a[0])) if ed.g.e.trace(d)[2]['class'] not in ('RbsHvacSystem','IndependentTag')]:
            sys.stderr.write('REFUSED: element %s owns dependent element(s) %s (its header deletion list names them); copying it corrupts the model (RVTEDIT_COPY_FORCE=1 overrides)\n'%(a[0],[(d,ed.g.e.trace(d)[2]['class']) for d in ed.dependents(int(a[0]))][:6])); sys.exit(4)
        elif k=='cp' and not os.environ.get('RVTEDIT_COPY_JOINED') and ed.joined_walls(int(a[0])):      # c3x-opusjudge 2026-11-23: a cloned wall keeps the source's join partners (one-sided joins at the new place); 2021 rme 625406 clone = CorruptModel, 3 single-variable fixes (bbox, join swap, header parent drop) = no Revit result
            sys.stderr.write('REFUSED: wall %s is joined to wall(s) %s; a copy would carry stale one-sided joins (RVTEDIT_COPY_JOINED=1 overrides)\n'%(a[0],ed.joined_walls(int(a[0]))[:6])); sys.exit(4)
        elif k=='cp': _nc=ed.add_copy(int(a[0]),float(a[1]),float(a[2]),float(a[3]) if len(a)>3 else 0.0); ed.new_copies=getattr(ed,'new_copies',[])+[(int(a[0]),_nc,(float(a[1]),float(a[2]),float(a[3]) if len(a)>3 else 0.0))]; print('copy',_nc)
        elif k=='av': ed.last_view=ed.add_view(int(a[0]),a[1]); print('new view',ed.last_view)
        elif k=='as': ed.last_sheet=ed.add_sheet(int(a[0]),a[1],a[2]); print('new sheet',ed.last_sheet)
        elif k=='pv': print('new viewport',ed.place_viewport(int(a[0]),ed.last_view if a[1]=='@' else int(a[1]),ed.last_sheet if a[2]=='@' else int(a[2]),*( [float(a[3]),float(a[4])] if len(a)>4 else [])))
        elif k=='crop': ed.set_crop(int(a[0]),*[float(x) for x in a[1:5]])
        elif k=='vt': ed.set_field(int(a[0]),'Viewport.m_attrId',int(a[1]).to_bytes(8,'little'),'8s')       # viewport type (Title w Line / No Title ..)
        elif k=='vtpl': ed.set_field(int(a[0]),'DBView.m_viewTemplateId',(int(a[1]) if int(a[1])>=0 else (1<<64)-1).to_bytes(8,'little'),'8s')       # assign / clear (-1) the view template
        elif k=='vds': ed.set_field(int(a[0]),'ViewDisplayModel.m_surfaces',{'wire':1,'wireframe':1,'hlr':2,'shaded':3,'shadededges':4,'rendering':5}.get(a[1].lower()) or int(a[1]),'<i')       # visual style
        elif k=='int': ed.set_num(int(a[0]),int(a[1]),int(a[2]),'Int')       # stored Int parameter, e.g. -1011002 = view detail level (1 coarse, 2 medium, 3 fine)
        elif k=='hide': ed.hide_in_view(int(a[0]),*[int(x) for x in a[1].split(',')])
        elif k=='ovr': ed.override_in_view(int(a[0]),[int(x) for x in a[1].split(',')],(int(a[2]),int(a[3]),int(a[4])) if a[2]!='ht' else 'ht')
        elif k=='ovx':
            kv=dict(x.split('=') for x in a[2].split(',')); c=kv.get('color')
            ed.override_in_view(int(a[0]),[int(x) for x in a[1].split(',')],rgb=(int(c[0:2],16),int(c[2:4],16),int(c[4:6],16)) if c else None,ht=kv.get('ht')=='1',lw=int(kv['lw']) if 'lw' in kv else None,tr=int(kv['tr']) if 'tr' in kv else None,fp=int(kv['fp']) if 'fp' in kv else None,fc=(int(kv['fc'][0:2],16),int(kv['fc'][2:4],16),int(kv['fc'][4:6],16)) if 'fc' in kv else None,clw=int(kv['clw']) if 'clw' in kv else None,cc=(int(kv['cc'][0:2],16),int(kv['cc'][2:4],16),int(kv['cc'][4:6],16)) if 'cc' in kv else None,cfp=int(kv['cfp']) if 'cfp' in kv else None,cfc=(int(kv['cfc'][0:2],16),int(kv['cfc'][2:4],16),int(kv['cfc'][4:6],16)) if 'cfc' in kv else None)       # ovx:VIEW:IDS:color=RRGGBB,ht=1,lw=7,tr=50
        elif k=='hidecat': ed.hide_categories(int(a[0]),*[int(x) for x in a[1].split(',')])       # e.g. -2000011 Walls, -2001330 Structural Columns
        elif k=='catovr':       # catovr:VIEW:CATID:RRGGBB|-[:lw[:cut]]
            ed.category_override(int(a[0]),int(a[1]),(int(a[2][0:2],16),int(a[2][2:4],16),int(a[2][4:6],16)) if a[2]!='-' else None,int(a[3]) if len(a)>3 and a[3] not in ('','-') else None,len(a)>4 and a[4]=='cut')
        elif k=='upl': ed.set_field(int(a[0]),'DBView.m_sheetViewportElemId',b'\xff'*8,'8s')       # un-place a view (after deleting its viewport)
        elif k=='at': print('new tag',ed.add_tag(int(a[0]),int(a[1]),*[float(x) for x in a[2:4]]))
        elif k=='tn': _nt=ed.add_text(int(a[0]),float(a[1]),float(a[2]),':'.join(a[3:])); ed.new_texts=getattr(ed,'new_texts',[])+[(_nt,':'.join(a[3:]))]; print('new text',_nt)
        elif k=='delv': print('deleted view',ed.delete_view(int(a[0])))
        elif k=='dels': print('deleted sheet',ed.delete_sheet(int(a[0])))
        elif k=='mvd': print(ed.move_dim_line(int(a[0]),float(a[1]),float(a[2])))
        elif k=='delf': print('deleted floor',ed.delete_floor(int(a[0])))
        elif k=='dele': ids=ed.owned_set(int(a[0])); print('deleting',ids); ed.delete(*ids)
        elif k=='rot': ed.rotate(int(a[0]),float(a[1]))
        elif k=='mv':
            try: print(ed.move(int(a[0]),float(a[1]),float(a[2]),float(a[3]) if len(a)>3 else 0.0))
            except NotImplementedError as _x:      # c4x-rvtdiff 2026-11-15: guard refusals ('... refused: ...') exit 4 with a clean REFUSED line instead of a traceback
                if 'refused' not in str(_x): raise
                sys.stderr.write('REFUSED: %s\n'%_x); sys.exit(4)
        elif k=='deps': print('dependents',int(a[0]),[(i,ed.g.e.trace(i)[2]['class']) for i in ed.dependents(int(a[0]))]); sys.exit(0)
        elif k=='del': ed.delete(*[int(x) for x in a[0].split(',')])
        else: sys.stderr.write('refusing: unknown operation name %r (nothing written; an unknown name used to be ignored and an unedited copy saved)\n'%k); sys.exit(4)
    ed.save(dst)
    if os.environ.get('RVTEDIT_GATE','0')!='0':      # save gate (rvt-ballet): structural self-check of the written file; refuse (delete the output, exit 2) on any problem. RVTEDIT_GATE=strict also checks added/deleted counts
        import selfcheck
        _ad=len(getattr(ed.g,'new',[]) or []) if os.environ['RVTEDIT_GATE']=='strict' else None; _de=len(getattr(ed.g,'deleted',[]) or []) if _ad is not None else None
        _pr=selfcheck.check(src,dst,_ad,_de)
        if not _pr: _pr=_verify_declared(dst,sys.argv[3:],getattr(ed,'last_view',None),getattr(ed,'last_sheet',None),src,getattr(ed,'new_texts',()),getattr(ed,'new_copies',()))
        if _pr:
            os.remove(dst); print('GATE FAIL (output removed):'); [print('  '+x) for x in _pr]; sys.exit(2)
        print('gate ok')
    os.replace(dst,_final)
    print('saved')
