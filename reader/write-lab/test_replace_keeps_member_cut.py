"""A replacement that spans a member boundary must keep the boundary where it is (2026 Snowdon Site: a record starting 4 B before a cut,
rewritten in place, moved the cut and Revit 2026 raised CorruptModelException)."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wlpart

def mk(parts):
    p = wlpart.Partition.__new__(wlpart.Partition)
    p.mem = [dict(raw=bytearray(b), dirty=False, delta=0) for b in parts]; p.n = len(parts)
    return p

def sizes(p): return [len(m['raw']) for m in p.mem]

def test_same_size_span_keeps_cut():
    p = mk([b'aaaaAAAA', b'BBBBbbbb', b'cccc'])
    p._replace(4, 8, b'WWWWXXXX')                     # 4 B in member 0, 4 B in member 1
    assert sizes(p) == [8, 8, 4]
    assert bytes(p.mem[0]['raw']) == b'aaaaWWWW' and bytes(p.mem[1]['raw']) == b'XXXXbbbb'

def test_grow_span_keeps_cut_and_total():
    p = mk([b'aaaaAAAA', b'BBBBbbbb'])
    p._replace(4, 8, b'WWWW12345678')
    assert sizes(p) == [8, 12] and b''.join(bytes(m['raw']) for m in p.mem) == b'aaaaWWWW12345678bbbb'
    assert [m['delta'] for m in p.mem] == [0, 4]

def test_shrink_span_below_first_part():
    p = mk([b'aaaaAAAA', b'BBBBbbbb'])
    p._replace(4, 8, b'WW')
    assert b''.join(bytes(m['raw']) for m in p.mem) == b'aaaaWWbbbb' and sizes(p) == [6, 4]

def test_three_member_span_keeps_all_cuts():
    p = mk([b'aaAA', b'BBBB', b'CCcc'])
    p._replace(2, 8, b'12345678')
    assert sizes(p) == [4, 4, 4] and b''.join(bytes(m['raw']) for m in p.mem) == b'aa12345678cc'

if __name__ == '__main__':
    for n, f in list(globals().items()):
        if n.startswith('test_'): f(); print('ok', n)
