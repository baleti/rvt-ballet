"""c9x-rvtadd: Revit's per-save bookkeeping for ONE new episode (decoded from paired Revit text-note and sheet adds on Snowdon 2024, identical shape):
 Global/DocumentIncrementTable: u32@2 +1; two mirrored 'User' entries (the old last entry E, 101 B) get count 1->2, 8 B (counter,0) inserted after its id and its tail id zeroed; a new copy E' (every counter/episode +1, new id, new time) is appended; the u32 after E (if any) +1.
 Global/History: u32@14 +1; the same u32 later in the stream (first repeat) +1 and 16 B guid + 0x28 inserted after it.
Pure functions on raw (decompressed) stream bytes."""
import struct,re,os,time
EL=101
def cur_episode(hist): return struct.unpack_from('<I',hist,14)[0]
HEAD=b'\x01\x00\x00\x00\xff\xff\xff\xff'
def _entries(raw,ctr):
    """(offset, length, delta) of the 'current' entries: count 1, id, name (utf16, any length), counter == ctr, tail id == id, 10 counters, ffffffff, +1 counter, 01"""
    out=[]; i=raw.find(HEAD)
    while i>=0:
        try:
            n=struct.unpack_from('<I',raw,i+12)[0]
            if 0<n<=64:
                d=2*n-8; L=EL+d
                if i+L<=len(raw) and struct.unpack_from('<I',raw,i+44+d)[0]==ctr and struct.unpack_from('<I',raw,i+48+d)[0]==struct.unpack_from('<I',raw,i+8)[0] and raw[i+100+d]==1 and raw[i+92+d:i+96+d]==b'\xff\xff\xff\xff':
                    out.append((i,L,d))
        except struct.error: pass
        i=raw.find(HEAD,i+1)
    return out
def dit(raw,newid=None,now=None):
    raw=bytearray(raw); ctr=struct.unpack_from('<I',raw,2)[0]; ms=_entries(bytes(raw),ctr)
    if len(ms)!=2: raise ValueError('DocumentIncrementTable layout not the decoded one (%d current entries found)'%len(ms))
    now=int(now or time.time())
    for p,L,d in reversed(ms):
        E=bytes(raw[p:p+L]); oid=struct.unpack_from('<I',E,8)[0]; nid=newid or (oid+1)
        N=bytearray(E)
        for o in (28+d,32+d,44+d): struct.pack_into('<I',N,o,struct.unpack_from('<I',N,o)[0]+1)
        for o in range(52+d,92+d,4): struct.pack_into('<I',N,o,struct.unpack_from('<I',N,o)[0]+1)
        struct.pack_into('<I',N,96+d,struct.unpack_from('<I',N,96+d)[0]+1)
        struct.pack_into('<I',N,8,nid); struct.pack_into('<I',N,48+d,nid); struct.pack_into('<I',N,40+d,now)
        O=bytearray(E); O[0]=E[0]+1; struct.pack_into('<I',O,48+d,0); O=O[:12]+struct.pack('<II',ctr,0)+O[12:]
        tail=bytearray(raw[p+L:])
        if len(tail)>=4 and struct.unpack_from('<I',tail,0)[0]==ctr: struct.pack_into('<I',tail,0,ctr+1)
        raw[p:]=bytes(O)+bytes(N)+bytes(tail)
    struct.pack_into('<I',raw,2,ctr+1); return bytes(raw)
def hist(raw,guid=None):
    raw=bytearray(raw); ep=struct.unpack_from('<I',raw,14)[0]; pat=struct.pack('<I',ep)
    q=bytes(raw).find(pat,18)
    if q<0: raise ValueError('History episode list not found')
    struct.pack_into('<I',raw,14,ep+1); struct.pack_into('<I',raw,q,ep+1)
    raw[q+4:q+4]=(guid or os.urandom(16))+b'\x28'; return bytes(raw)
