import zlib
GZ=None
def _run(payload,pos,CH=1<<16):
    mv=memoryview(payload); do=zlib.decompressobj(-15); p=pos+10; parts=[]; n=len(payload)
    while p<n and not do.eof:
        parts.append(do.decompress(mv[p:p+CH])); p=min(p+CH,n)
    end=(p-len(do.unused_data))+8 if do.eof else None
    return b''.join(parts),end,do.eof
def members(payload,start):
    import rvtw
    out=[]; pos=start; n=len(payload)
    while pos+10<=n and payload[pos:pos+4]==rvtw.GZ:
        try: raw,end,eof=_run(payload,pos)
        except zlib.error: break
        if not eof: break
        out.append((pos,end,len(raw))); pos=end+32
    return out
def read_member(payload,pos):
    raw,end,eof=_run(payload,pos); return raw,end
