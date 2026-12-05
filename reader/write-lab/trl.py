import sys, olefile
sys.path.insert(0, __import__('os').path.dirname(__import__('os').path.abspath(__file__)))
from rvtfmt import *
f=sys.argv[1]
o=olefile.OleFileIO(f)
for p in o.listdir(streams=True):
    n='/'.join(p); d=o.openstream(p).read()
    if len(d)>=PAGE_STORED:
        print(n,len(d),len(d)//PAGE_STORED, len(d)%PAGE_STORED)
        for k in range(min(3,len(d)//PAGE_STORED)):
            t=d[k*PAGE_STORED+PAGE_PAYLOAD:(k+1)*PAGE_STORED]
            print(' trailer',k,t[:48].hex(), len(set(t)))
        break
