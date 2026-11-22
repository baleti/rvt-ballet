"""Also: dit_next old_key (superseded record points at its partition key). Episode bookkeeping counters are u32: a low byte 0xff must carry (rvt_dit_episode.dit_next save counter at 2,
rvt_new_episode.hist_next episode counter at 14). Synthetic bytes only. Fails on the old single-byte increments."""
import os, sys, struct, uuid
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools'))
import rvt_dit_episode as D

def rec(rid, name, epa, epb, save):
    nb = D._name_block(name)
    rest = [epa, epb, 0, 1700000000, save, rid] + [100 + k for k in range(10)] + [0xffffffff, 7]
    return struct.pack('<3I', 1, 0xffffffff, rid) + nb + struct.pack('<18I', *rest) + b'\x01'

def main():
    save = 0x1ff
    r = rec(50, 'User', 0x1fe, 0x1ff, save)
    x = b'\x05\x00' + struct.pack('<I', save) + b'\x00' * 6 + r + struct.pack('<I', save) + b'\x00' * 8 + r + struct.pack('<I', 9)
    assert len(D._recs(x)) == 2, D._recs(x)
    y = D.dit_next(x, 1800000000, 1)
    assert struct.unpack_from('<I', y, 2)[0] == save + 1, hex(struct.unpack_from('<I', y, 2)[0])
    z = D.dit_next(x, 1800000000, 1, old_key=7)      # superseded record: (save, old_key) pair after its id, trailing id word = old_key
    k = z.find(struct.pack('<3I', 2, 0xffffffff, 50))
    assert k >= 0 and struct.unpack_from('<2I', z, k + 12) == (save, 7), z[k:k+24].hex()
    assert struct.unpack_from('<2I', D.dit_next(x, 1800000000, 1), k + 12) == (save, 0)
    import rvt_new_episode as N
    EP = 0x2ff
    h = bytes(14) + struct.pack('<I', 0x1ff) + b'\x00' * 6 + b'\x66\x0a\x00\x00' + struct.pack('<I', EP) + b'\x00' * 8
    g = uuid.UUID(int=1)
    o = N.hist_next(h, EP, g)
    assert struct.unpack_from('<I', o, 14)[0] == 0x200
    assert len(o) == len(h) + 17 and o[28:32] == struct.pack('<I', EP + 1) and o[32:48] == g.bytes_le and o[48] == 0x28
    print('ok')

if __name__ == '__main__':
    main()
