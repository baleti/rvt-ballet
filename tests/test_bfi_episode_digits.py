"""rvt_bfi_episode.bfi_next: the save-count text is length-prefixed by its DIGIT COUNT (Autodesk Site 2026 has '102' after 03 00 00 00;
the model hard-coded the 2-digit prefix and refused). Synthetic BasicFileInfo-shaped bytes; fails without the fix."""
import os, sys, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools'))
import rvt_bfi_episode as B
U = lambda t: t.encode('utf-16le')

def bfi(n):
    g = '478a7352-108f-45ab-b95a-1cec0276a9ce'
    return (b'\x0e\x00\x00\x00' + b'E\x00N\x00U\x00\x00' + struct.pack('<I', n) + U('$') + U(g) + U('$') + U(g) +
            struct.pack('<I', len(str(n))) + U(str(n)) + U('$00000000-0000-0000-0000-000000000000') +
            U('latest: ') + U(str(n)) + U(' Increments: ') + U(str(n)) + U('\r\n'))

def main():
    ng = '11111111-2222-3333-4444-555555555555'
    for n in (42, 102, 5):
        y, docs = B.bfi_next(bfi(n), [ng])
        assert len(docs) == 1 and U(ng) in y
        m = n + 1
        assert struct.pack('<I', len(str(m))) + U(str(m)) in y and U('latest: ') + U(str(m)) in y and U('Increments: ') + U(str(m)) in y, n
        assert struct.unpack_from('<I', y, y.find(b'E\x00N\x00U\x00') + 7)[0] == m
    try:
        B.bfi_next(bfi(99), [ng]); raise SystemExit('99 -> 100 must be refused (string length change)')
    except ValueError:
        pass
    print('ok')

if __name__ == '__main__':
    main()
