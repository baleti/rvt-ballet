"""shared fail-closed rules of gen_fill (copies, so other builders can import them without running gen_fill's CLI)"""
import struct,os,re,sys; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import rvtgen
def rvt_year(path):
    import olefile
    try: return int(re.search(r'(20[12]\d)',olefile.OleFileIO(path).openstream('BasicFileInfo').read().decode('utf-16le','ignore')).group(1))
    except Exception: return None
def header_partitions(path):
    import olefile; o=olefile.OleFileIO(path); r=[]
    for e in o.listdir():
        if e[0]=='Partitions' and len(e)==2 and e[1].isdigit():
            d=o.openstream(e).read(64)
            if len(d)>=18 and struct.unpack_from('<I',d,14)[0]>0: r.append('Partitions/'+e[1])
    o.close(); return r
def newest_element_partition(path):
    """highest Partitions/N that owns ElemTable rows (gen_fill rule, write-lab 6d23c5b)"""
    _tr,_wh=rvtgen.row_partitions(path); own={p for p in _wh.values() if p}
    return max(own,key=lambda p:int(p.split('/')[1])) if own else None
def owned_refs(T):
    pat=re.compile(r'(m_fontId|ategoryId|CatId)$')
    return sorted({n for n,o,e,_ in T['log'] if pat.search(n) and not n.startswith(('Element.','GInfo.'))})
