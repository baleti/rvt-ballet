"""link path guard: empty/blank/control/NUL/oversize paths are refused, normal and astral unicode accepted (fails without check_path)"""
import links_edit as L
def test_guard():
    for p in ['','  ','a\x00b','a\nb','x'*32001,None]:
        try: L.check_path(p)
        except ValueError: continue
        raise AssertionError(repr(p)[:20])
    for p in ['a.rvt','sub\\T24.rvt','x\U0001F600y.rvt','L'*1000]: L.check_path(p)
if __name__=='__main__': test_guard(); print('ok')
def test_offset():
    for v in [float('nan'),float('inf'),1e308,-2e5,'1']:
        try: L.check_offset(v)
        except ValueError: continue
        raise AssertionError(v)
    L.check_offset(0,1.0,-100000,105600)
if __name__=='__main__': test_offset(); print('ok offset')
def test_enc_astral():
    import struct
    for t in ['abc','x\U0001F600y','\U0001F600'*5,'']:
        b=L.enc(t); assert struct.unpack_from('<I',b)[0]==(len(b)-4)//2, t
if __name__=='__main__': test_enc_astral(); print('ok enc')
