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
