"""run_fast.py <rvtedit args>: run rvtedit with the fast gzip-member patches monkeypatched in (for A/B tests of patches/)."""
import sys,os,importlib.util,runpy
H=os.path.dirname(os.path.abspath(__file__)); EL=os.path.dirname(H)
sys.path[:0]=[H,EL,'~/rvt-research/write-lab','~/rvt-research']
import rvtw,rvtw_fast_members as F; rvtw.members=F.members; rvtw.read_member=F.read_member
sp=importlib.util.spec_from_file_location('wlpart',os.path.join(H,'wlpart_fast.py')); wp=importlib.util.module_from_spec(sp); sys.modules['wlpart']=wp; sp.loader.exec_module(wp)
_oi=rvtw.Stream.__init__; _ob=rvtw.Stream.build      # unchanged payload => keep the original stream bytes (no re-encode of the last page, so a no-op save is byte-identical)
def _init(self,data,*a,**k): _oi(self,data,*a,**k); self._orig=bytes(data)
def _build(self,payload=None,*a,**k):
    if payload is not None and bytes(payload)==bytes(self.payload): return self._orig
    return _ob(self,payload,*a,**k)
rvtw.Stream.__init__=_init; rvtw.Stream.build=_build
sys.argv=[os.path.join(EL,'rvtedit.py')]+sys.argv[1:]; runpy.run_path(sys.argv[0],run_name='__main__')
