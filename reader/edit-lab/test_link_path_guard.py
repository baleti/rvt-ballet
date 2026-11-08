"""link path guard: empty/blank/control/NUL/oversize paths are refused, normal and astral unicode accepted (fails without check_path)"""
import links_edit as L
def test_guard():
    for p in ['','  ','a\x00b','a\nb','x'*32001,None]:
        try: L.check_path(p)
        except ValueError: continue
        raise AssertionError(repr(p)[:20])
    for p in ['a.rvt','sub\\T24.rvt','x\U0001F600y.rvt','L'*1000]: L.check_path(p)
if __name__=='__main__': test_guard(); print('ok')
