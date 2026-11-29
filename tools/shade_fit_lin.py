import sys; sys.path.insert(0,'wtp/tools')
import numpy as np, shade_fit as s
Rs=[];Fs=[];Ns=[]
for ref,k in [('S1456977','S001'),('S1457064','S202')]:
    R,F,n=s.samples('oracle/2022_rst_basic/%s.pdf'%ref,'iso/2022_rst_basic_%s_flat.pdf'%k,'iso/2022_rst_basic_%s_camnormal.pdf'%k)
    g=lambda a:a.mean(1); m=(g(F)<245)&(g(R)<252)
    print(k,m.sum())
    Rs.append(g(R)[m]);Fs.append(g(F)[m]);Ns.append(n[m])
R=np.concatenate(Rs);F=np.concatenate(Fs);n=np.concatenate(Ns)
I=R/F
X=np.c_[np.ones(len(n)),n]
for nm,A,y in [('I=a+b.n',X,I)]:
    c,*_=np.linalg.lstsq(A,y,rcond=None); r=y-A@c
    print(nm,np.round(c,3),'rms',r.std().round(3),'|L|',np.linalg.norm(c[1:]).round(3),'Ldir',np.round(c[1:]/np.linalg.norm(c[1:]),3))
    pr=np.clip(F*(A@c),0,255); print('grey rms err',np.sqrt(((pr-R)**2).mean()).round(1),'vs flat',np.sqrt(((F-R)**2).mean()).round(1))
