import subprocess, sys, tempfile, os, hashlib
R='~/rvt-research'; so=open(R+'/rvt_core.abi3.so','rb').read()
f=R+'/samples/2017_2_Bloomsbury_160517_Solids.ifc.RVT'
cases={'real':None,'empty':b'','trunc_half':so[:len(so)//2],'trunc_1':so[:-1],'trunc_4k':so[:4096],'garbage':os.urandom(9000),'nonelf':b'x'*200}
ref=None
for n,c in cases.items():
    d=tempfile.mkdtemp()
    if c is not None: open(d+'/rvt_core.abi3.so','wb').write(c)
    code="import sys;sys.path.insert(0,sys.argv[1]);sys.path.insert(1,%r);sys.argv=['rvt2text',sys.argv[2]];import runpy;runpy.run_path(%r+'/rvt2text.py',run_name='__main__')"%(R,R)
    r=subprocess.run([sys.executable,'-c',code,d,f],capture_output=True,timeout=900)
    h=hashlib.sha256(r.stdout).hexdigest()[:12]
    if ref is None: ref=h
    print(n,r.returncode,len(r.stdout),h,'SAME' if h==ref else 'DIFF',r.stderr[-120:])
