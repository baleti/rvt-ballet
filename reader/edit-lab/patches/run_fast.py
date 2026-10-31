"""run_fast.py <rvtedit args>: run rvtedit with the fast gzip-member patches monkeypatched in (for A/B tests of patches/)."""
import sys,os,importlib.util,runpy
H=os.path.dirname(os.path.abspath(__file__)); EL=os.path.dirname(H)
sys.path[:0]=[H,EL,'~/rvt-research/write-lab','~/rvt-research']
import rvtw,rvtw_fast_members as F; rvtw.members=F.members; rvtw.read_member=F.read_member
# wlpart: patch the CURRENT write-lab/wlpart.py text (not a stale copy): replace the per-member `do.decompress(P[i+10:])` block by the chunked inflate; if the owner has merged it already the pattern is absent and the file is used as is
_wsrc=open('~/rvt-research/write-lab/wlpart.py').read()
_old="""            do=zlib.decompressobj(-15)
            try: raw=do.decompress(P[i+10:]); ok=do.eof
            except zlib.error: ok=False
            if not ok: pos=i+4; continue
            end=len(P)-len(do.unused_data)+8
"""
_new="""            try: raw,end,ok=_fm._run(P,i)
            except zlib.error: ok=False
            if not ok: pos=i+4; continue
"""
if _old in _wsrc: _wsrc=_wsrc.replace(_old,_new).replace("import ","import rvtw_fast_members as _fm\nimport ",1)
else: sys.stderr.write('run_fast: wlpart patch pattern not found (already merged?) - using wlpart.py as is\n')
wp=importlib.util.module_from_spec(importlib.util.spec_from_loader('wlpart',loader=None)); wp.__file__='~/rvt-research/write-lab/wlpart.py'; sys.modules['wlpart']=wp; exec(compile(_wsrc,wp.__file__,'exec'),wp.__dict__)
_oi=rvtw.Stream.__init__; _ob=rvtw.Stream.build      # unchanged payload => keep the original stream bytes (no re-encode of the last page, so a no-op save is byte-identical)
def _init(self,data,*a,**k): _oi(self,data,*a,**k); self._orig=bytes(data)
def _build(self,payload=None,*a,**k):
    if payload is not None and bytes(payload)==bytes(self.payload): return self._orig
    return _ob(self,payload,*a,**k)
rvtw.Stream.__init__=_init; rvtw.Stream.build=_build
sys.argv=[os.path.join(EL,'rvtedit.py')]+sys.argv[1:]; runpy.run_path(sys.argv[0],run_name='__main__')
