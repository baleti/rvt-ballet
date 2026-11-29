"""rvtw: paged / gzip-member / ECC stream writer for Revit files (see LOG.md)"""
import sys, zlib, struct
import os as _os; _H=_os.path.dirname(_os.path.abspath(__file__))
for _p in (_H, _os.path.dirname(_H)):
    if _p not in sys.path: sys.path.insert(0,_p)
import numpy as np
import cfb, ecc
PAGE_STORED=65249; PAGE_PAYLOAD=64896
GZ=b'\x1f\x8b\x08\x00'
PLAIN={'BasicFileInfo','Contents','TransmissionData','ProjectInformation','RevitPreview4.0'}

class Stream:
    """An ECC-paged stream: payload bytes (data of all pages) + layout of the last page."""
    def __init__(self, data):
        self.orig=data
        full=len(data)//PAGE_STORED; self.full=full
        last=data[full*PAGE_STORED:]
        self.N_last=len(last)
        parts=[data[i*PAGE_STORED:i*PAGE_STORED+PAGE_PAYLOAD] for i in range(full)]
        if last:
            d,u,L=ecc.params(len(last)); cap=(u*(L-d))//8
            parts.append(last[:cap]); self.cap_last=cap
            bits=np.unpackbits(np.frombuffer(last,dtype=np.uint8),bitorder='little')
            self.spare=bits[cap*8:u*(L-d)].copy()
        else: self.cap_last=0; self.spare=np.zeros(0,dtype=np.uint8)
        self.payload=b''.join(parts)
    def build(self, payload=None, N_last=None, keep_spare=False):
        payload=self.payload if payload is None else payload
        full=len(payload)//PAGE_PAYLOAD; rem=len(payload)-full*PAGE_PAYLOAD
        out=[]
        for i in range(full):
            out.append(ecc.parity(payload[i*PAGE_PAYLOAD:(i+1)*PAGE_PAYLOAD],PAGE_STORED))
        tail=payload[full*PAGE_PAYLOAD:]
        if N_last is None:
            N_last=self.N_last if (full==self.full) else None
        if tail or N_last:
            if N_last is None or ecc.data_capacity(N_last)<len(tail):
                N_last=min_last_page(len(tail))
            if keep_spare and len(self.spare):
                d,u,L=ecc.params(N_last); nd=u*(L-d)
                bits=np.zeros(nd,dtype=np.uint8); tb=np.unpackbits(np.frombuffer(tail,dtype=np.uint8),bitorder='little'); bits[:len(tb)]=tb
                sp=self.spare[:nd-len(tb)] if True else None
                if len(sp)==nd-len(tb): bits[len(tb):]=sp
                out.append(np.packbits(ecc._encode_bits(bits,N_last),bitorder='little').tobytes())
            else:
                out.append(ecc.parity(tail,N_last))
        return b''.join(out)

def min_last_page(r):
    """smallest N whose data capacity >= r bytes"""
    N=max(r+8,137)
    while True:
        p=ecc.params(N)
        if p and ecc.data_capacity(N)>=r: return N
        N+=1

def members(payload, start):
    """list of (pos, end) gzip members (end includes the 8-byte crc/isize); skipping 32-byte frames between them"""
    out=[]; pos=start
    while pos+10<=len(payload) and payload[pos:pos+4]==GZ:
        do=zlib.decompressobj(-15)
        try: raw=do.decompress(payload[pos+10:])
        except zlib.error: break
        if not do.eof: break
        end=len(payload)-len(do.unused_data)+8
        out.append((pos,end,len(raw)))
        pos=end+32
    return out

import os
def _fixed_tail(k):
    """k empty fixed-Huffman blocks (10 bits each: BFINAL, BTYPE=01, EOB 0000000), the last one final, byte-padded: 2..5 bytes for k=1..4"""
    bits=[]
    for i in range(k): bits+=[1 if i==k-1 else 0,1,0]+[0]*7
    out=bytearray((len(bits)+7)//8)
    for i,b in enumerate(bits):
        if b: out[i>>3]|=1<<(i&7)
    return bytes(out)
_FIXED_TAILS=tuple(_fixed_tail(k) for k in (1,2,3,4))

def deflate_to_size(raw, target, pick=None):
    """raw-deflate stream of exactly `target` bytes that inflates to raw (padding with empty stored blocks)"""
    best=None; cands=[]
    pick=int(os.environ.get('WL_PICK','0')) if pick is None else pick
    for lvl in range(1,10):
        for mem in (8,9):
            for strat in (zlib.Z_DEFAULT_STRATEGY, zlib.Z_FILTERED):
                co=zlib.compressobj(lvl,zlib.DEFLATED,-15,mem,strat)
                z=co.compress(raw)+co.flush(zlib.Z_FULL_FLUSH)
                for fin in _FIXED_TAILS:      # c4x-opusadds 2026-11-23: always end with an empty FIXED final block, as Revit does (a STORED final block = 8/8 VM FAIL on re-stored Latest)
                    s=len(z)+len(fin)
                    pad=target-s
                    if pad>=0 and pad%5==0:
                        cand=z+b'\x00\x00\x00\xff\xff'*(pad//5)+fin
                        cands.append((pad,lvl,mem,strat,fin,cand))
    if not cands: raise ValueError('cannot reach exact size %d'%target)
    cands.sort(key=lambda x:x[:5])
    return cands[min(pick,len(cands)-1)][5]

def gz_member(raw, hdr, target_deflate_len=None):
    z=deflate_to_size(raw,target_deflate_len) if target_deflate_len else None
    if z is None:
        co=zlib.compressobj(int(os.environ.get('WL_LEVEL','9')),zlib.DEFLATED,-15); z=co.compress(raw)+co.flush()
    return hdr+z+struct.pack('<II',zlib.crc32(raw)&0xffffffff,len(raw)&0xffffffff)

def read_member(payload,pos):
    do=zlib.decompressobj(-15); raw=do.decompress(payload[pos+10:])
    end=len(payload)-len(do.unused_data)+8
    return raw,end


def elemtable_id_width(et):
    """element id width (8 or 4) from the DECOMPRESSED Global/ElemTable bytes (u16 + u32 count at +2, rows from +6).
    8-byte ids use 40-byte rows, 4-byte ids 28-byte rows. Projects leave < 32 bytes after the 40-byte rows, but Autodesk sample
    FAMILIES 2024-2026 carry a 600-byte trailer, so 'remainder < 32' alone said 4 for them (c3x-opusjudge 262, 2026-11-29).
    Rule measured on 11 sample families 2016-2026 + 66 projects/templates 2017-2026: 8 when the 40-byte rows fit and either the
    remainder is < 32 or the ids read at a 28-byte stride are NOT strictly increasing (they are in every real 4-byte table)."""
    import struct
    n = struct.unpack_from('<I', et, 2)[0]; r40 = len(et) - 6 - 40 * n
    if r40 < 0: return 4
    if r40 < 32: return 8
    if 6 + 28 * n > len(et): return 8
    ids = struct.unpack_from('<%dI' % n, b''.join(et[6 + 28 * q:6 + 28 * q + 4] for q in range(n))) if n else ()
    return 4 if all(a < b for a, b in zip(ids, ids[1:])) else 8
