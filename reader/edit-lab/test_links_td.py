import struct,sys,os
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from links_edit import td_patch
X=('<TransmissionData><ExternalFileReference><ElementId>7</ElementId><LastSavedPath>a.rvt</LastSavedPath>'
   '<DesiredPath>a.rvt</DesiredPath><LastSavedAbsolutePath>C:\\a.rvt</LastSavedAbsolutePath></ExternalFileReference></TransmissionData>')
TAIL='STALETAILxx'
def mk(x): return struct.pack('<I',len(x)+2)+(x+TAIL).encode('utf-16le')
def test_identity():
    raw=mk(X); assert td_patch(raw,99)==raw and td_patch(raw,7)==raw
def test_rename_len_and_tail():
    out=td_patch(mk(X),7,newpath='bb.rvt')
    xml=out[4:].decode('utf-16le'); end=xml.index('</TransmissionData>')+19
    assert struct.unpack('<I',out[:4])[0]==end+2 and xml[end:]==TAIL
    assert xml.count('bb.rvt')==3 and 'a.rvt' not in xml

def test_set_cad_path_fields():
    from links_edit import set_cad_path, enc
    P='std::pair< AString, AString >.'
    log=[(0,'ImportFileData.m_fullName',10,30,'x'),(0,'ImportFileData.m_fileNameOnly',30,50,'x'),
         (0,'ExternalResourceRef.m_displayPath',50,70,'x'),
         (0,P+'first',70,80,'Path'),(0,P+'second',80,100,'x'),
         (0,P+'first',100,110,'Other'),(0,P+'second',110,120,'x')]
    got=[]
    class E:  # synthetic stand-in for Edit: no Autodesk data
        class g:
            class e:
                @staticmethod
                def trace(eid): return (0,0,0,log)
        def _rec_edit(self,eid,edits): got.extend(edits)
    n=set_cad_path(E(),5,'C:\\d\\Renamed.dwg')
    assert n==4 and [g[0] for g in got]==[10,30,50,80]
    assert got[0][2]==enc('C:\\d\\Renamed.dwg') and got[1][2]==enc('Renamed.dwg')

def test_add_link_instance_roundtrip():
    import pytest,tempfile
    src=os.path.expanduser('~/office-collection/links/w/mk_link24.rvt')       # Revit-made empty project + one link type + 2 instances (no Autodesk sample content)
    if not os.path.exists(src): pytest.skip('mk_link24.rvt not present')
    os.environ['PART']='Partitions/1'
    import rvtedit,links_edit
    ed=rvtedit.Edit(src); nid=links_edit.add_link_instance(ed,2747,50); dst=os.path.join(tempfile.mkdtemp(),'o.rvt'); ed.save(dst)
    t=rvtedit.Edit(dst).g.e.trace(nid); assert t[2]['class']=='RvtLinkInstance' if isinstance(t[2],dict) else 'RvtLinkInstance' in str(t[2])
    f={l[1]:l[4] for l in t[3] if len(l)>4}; assert f['RvtLinkInstance.m_name']=='3' and abs(float(str(f['Trf.m_or']).strip('[]').split(',')[0])-100.0)<1e-9

def _mk():
    import pytest
    src=os.path.expanduser('~/office-collection/links/w/mk_link24.rvt')
    if not os.path.exists(src): pytest.skip('mk_link24.rvt not present')
    os.environ['PART']='Partitions/1'; return src
def _fields(path,eid):
    import rvtedit
    return {l[1]:l[4] for l in rvtedit.Edit(path).g.e.trace(eid)[3] if len(l)>4}
def test_move_instance_roundtrip(tmp_path):
    import rvtedit,links_edit
    src=_mk(); ed=rvtedit.Edit(src); links_edit.set_instance_transform(ed,2747,dx=10); ed.save(str(tmp_path/'o.rvt'))
    f=_fields(str(tmp_path/'o.rvt'),2747); assert abs(float(str(f['Trf.m_or']).strip('[]').split(',')[0])-60.0)<1e-9
    g=_fields(str(tmp_path/'o.rvt'),2745); assert abs(float(str(g['Trf.m_or']).strip('[]').split(',')[0]))<1e-9      # untouched
def test_link_path_edit_roundtrip(tmp_path):
    import rvtedit,links_edit
    src=_mk(); ed=rvtedit.Edit(src); n=links_edit.set_link_path(ed,2744,'C:/wl/T24b.rvt'); assert n>=3; ed.save(str(tmp_path/'o.rvt'))
    f=_fields(str(tmp_path/'o.rvt'),2744); assert f['ModelPath.m_path']=='C:/wl/T24b.rvt' and f['ExternalResourceRef.m_displayPath']=='C:/wl/T24b.rvt'
def test_delete_instance_roundtrip(tmp_path):
    import rvtedit
    src=_mk(); ed=rvtedit.Edit(src); ed.delete(2747); ed.save(str(tmp_path/'o.rvt'))
    ids=set(rvtedit.Edit(str(tmp_path/'o.rvt')).g.e.m.ids); assert 2747 not in ids and 2745 in ids and 2744 in ids

def test_save_atomic_overwrite_in_place(tmp_path):
    import shutil,rvtedit,links_edit
    src=_mk(); work=str(tmp_path/'w.rvt'); shutil.copy(src,work)
    ed=rvtedit.Edit(work); links_edit.set_instance_transform(ed,2747,dx=10); links_edit.save_atomic(ed,work)       # overwrite the file it was read from
    f=_fields(work,2747); assert abs(float(str(f['Trf.m_or']).strip('[]').split(',')[0])-60.0)<1e-9
    assert [p.name for p in tmp_path.iterdir()]==['w.rvt']          # no temp leftovers
def test_save_atomic_failure_keeps_original(tmp_path):
    import shutil,pytest,links_edit
    src=_mk(); work=str(tmp_path/'w.rvt'); shutil.copy(src,work); before=open(work,'rb').read()
    class Bad:
        def save(self,p): open(p,'wb').write(b'partial'); raise RuntimeError('boom')
    with pytest.raises(RuntimeError): links_edit.save_atomic(Bad(),work)
    assert open(work,'rb').read()==before and [p.name for p in tmp_path.iterdir()]==['w.rvt']

def test_target_problem(tmp_path):
    import shutil,links_edit
    src=_mk(); good=str(tmp_path/'g.rvt'); shutil.copy(src,good)
    assert links_edit.target_problem(good) is None
    assert links_edit.target_problem(str(tmp_path/'none.rvt'))=='missing'
    open(tmp_path/'e.rvt','wb').write(b''); assert links_edit.target_problem(str(tmp_path/'e.rvt'))=='empty'
    open(tmp_path/'r.rvt','wb').write(os.urandom(5000)); assert 'compound' in links_edit.target_problem(str(tmp_path/'r.rvt'))
    data=open(src,'rb').read(); open(tmp_path/'t.rvt','wb').write(data[:len(data)//2]); assert links_edit.target_problem(str(tmp_path/'t.rvt'))
def test_transform_extremes_roundtrip(tmp_path):
    import rvtedit,links_edit
    src=_mk(); ed=rvtedit.Edit(src)
    links_edit.set_instance_transform(ed,2747,dx=1e5,dy=-1e5,dz=100000.5,rot_deg=90,absolute=True); ed.save(str(tmp_path/'o.rvt'))
    f=_fields(str(tmp_path/'o.rvt'),2747); o=[float(x) for x in str(f['Trf.m_or']).strip('[]').split(',')]
    assert o==[1e5,-1e5,100000.5]
    import re; m=[float(x) for x in re.findall(r'-?[\d.]+(?:e-?\d+)?',str(f['Trf.m_3x3']))]
    assert abs(m[0])<1e-12 and abs(abs(m[1])-1)<1e-12      # 90 degree rotation about Z
def test_remove_link_type_and_instances_roundtrip(tmp_path):
    import rvtedit
    src=_mk(); ed=rvtedit.Edit(src)
    for i in (2747,2745,2744): ed.delete(i)
    ed.save(str(tmp_path/'o.rvt'))
    ids=set(rvtedit.Edit(str(tmp_path/'o.rvt')).g.e.m.ids); assert not ({2744,2745,2747}&ids)
def test_delete_added_instance_cleans_registry(tmp_path):
    import rvtedit,links_edit,struct,sys
    sys.path.insert(0,'~/rvt-research/write-lab'); import rvtw
    def latest(f):
        c=rvtedit.Edit(f).g.e.m.c; s=rvtw.Stream(c.streams()['Global/Latest'].data); P=s.payload; return rvtw.read_member(P,P.find(rvtw.GZ))[0]
    src=_mk(); ed=rvtedit.Edit(src); nid=links_edit.add_link_instance(ed,2745,10,0,name='3'); ed.save(str(tmp_path/'a.rvt'))
    ed=rvtedit.Edit(str(tmp_path/'a.rvt')); links_edit.delete_link_instance(ed,nid); ed.save(str(tmp_path/'b.rvt'))
    ids=set(rvtedit.Edit(str(tmp_path/'b.rvt')).g.e.m.ids); assert nid not in ids and 2745 in ids and 2747 in ids
    assert latest(str(tmp_path/'b.rvt')).count(nid.to_bytes(8,'little'))==0 and latest(src)==latest(str(tmp_path/'b.rvt'))      # registry back to the host's own
def test_save_atomic_refuses_empty_partition_member(tmp_path):
    import rvtedit,links_edit,pytest
    src=_mk(); ed=rvtedit.Edit(src); nid=links_edit.add_link_instance(ed,2745,10,0,name='3'); ed.save(str(tmp_path/'a.rvt'))
    assert links_edit.empty_partition_members(src)==[] and links_edit.empty_partition_members(str(tmp_path/'a.rvt'))==[]
    ed=rvtedit.Edit(str(tmp_path/'a.rvt')); links_edit.delete_link_instance(ed,nid)       # the only added instance: empties its members
    with pytest.raises(ValueError): links_edit.save_atomic(ed,str(tmp_path/'b.rvt'))
    assert not (tmp_path/'b.rvt').exists()
def test_set_link_path_relative_sets_flag(tmp_path):
    import rvtedit,links_edit
    src=_mk(); ed=rvtedit.Edit(src); n=links_edit.set_link_path(ed,2744,'T24.rvt',pathtype='Relative to Central Model',relative=True); assert n>=4; ed.save(str(tmp_path/'o.rvt'))
    f=_fields(str(tmp_path/'o.rvt'),2744); assert f['ModelPath.m_path']=='T24.rvt'
    g=rvtedit.Edit(str(tmp_path/'o.rvt')).g; log=g.e.trace(2744)[3]; l=[x for x in log if x[1]=='RvtLinkSymbol.m_relative'][0]; assert bytes(g.bj[l[2]:l[3]])==b'\x01'
def test_td_astral_len():
    out=td_patch(mk(X),7,newpath='x\U0001F600.rvt')
    body=out[4:]; xml=body.decode('utf-16le'); end=xml.index('</TransmissionData>')+19
    units=len(xml[:end].encode('utf-16le'))//2
    assert struct.unpack('<I',out[:4])[0]==units+2 and xml[end:]==TAIL
if __name__=='__main__': test_td_astral_len(); print('ok astral td')
