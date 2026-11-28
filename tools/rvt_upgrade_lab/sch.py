import sys,os
sys.path.insert(0,os.path.expanduser('~/src/rvt-ballet'))
from rvtballet import segedit; segedit._paths()
import olefile, rvtfmt, fmt_parser as fp
def schema(path):
    o=olefile.OleFileIO(path); cls,extra=fp.parse(rvtfmt.inflate_stream(o.openstream('Formats/Latest').read())[1]); return cls,extra
if __name__=='__main__':
    c,e=schema(sys.argv[1]); print(type(c),len(c)); 
    x=c[0] if isinstance(c,list) else list(c.items())[0]; print(repr(x)[:1500]); print(type(e), repr(e)[:300])
