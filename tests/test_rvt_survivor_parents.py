"""rvt_survivor_parents.header_hits: a surviving element whose header parent list names a deleted id is reported, also
past the 6th list entry (the decoder's logged value is cut at 60 characters, so lists are read from their bytes); headers
of deleted elements and lists without deleted ids are not reported (synthetic partition bytes, fake decoder)."""
import os, struct, sys, types

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools'))
import rvt_survivor_parents as S

W = 8; EHT = b'\x13\x05'


def _gen(headers):
    """headers: [(eid, {list name: [ids]})]; the header body holds each list as u32 count + W-byte ids"""
    bj = bytearray(); spans = {}
    for eid, lists in headers:
        body = bytearray(EHT); sp = []
        for name, ids in lists.items():
            raw = struct.pack('<I', len(ids)) + b''.join(i.to_bytes(W, 'little') for i in ids)
            sp.append((name, len(body), len(body) + len(raw), ids)); body += raw
        start = len(bj); bj += eid.to_bytes(W, 'little') + struct.pack('<I', len(body)) + body + b'\0\0\0\0'
        spans[start] = [(n, start + W + 4 + o, start + W + 4 + e, ids) for n, o, e, ids in sp]
    bj += b'\xff' * 16

    class Dec:
        log = []; trace = False
        def record(self, buf, at, flag):      # log entries: (depth, name, start, end, value cut at 60 chars like rvt_decode)
            self.log = [(0, 'ElementParents.' + n, o, e, str(['EID(%d)' % i for i in ids])[:60]) for n, o, e, ids in spans[at + 4]]
    return types.SimpleNamespace(W=W, bj=bytes(bj), EHT=EHT, e=types.SimpleNamespace(m=types.SimpleNamespace(dec=Dec())))


def test_survivor_naming_deleted_parent_reported_past_60_chars():
    dead, kid, other = 582607, 4909, 600000
    long_list = [329, 4843, 4909, 32567, 577976, 578051, 578058, 578067, 581022, dead]      # Structural 2024 holder 4909: 10th entry
    g = _gen([(kid, {'m_deletion': long_list}), (other, {'m_deletion': [other, dead + 1]})])
    assert S.header_hits(g, [dead], alive={kid, other}) == [(kid, 'm_deletion', dead)]


def test_deleted_owner_and_clean_lists_not_reported():
    dead, kid = 573386, 585317
    g = _gen([(kid, {'m_regenOnly': [12], 'm_deletion': [kid], 'm_appearanceParents': [dead + 1]})])
    assert S.header_hits(g, [dead], alive={kid}) == []
    g = _gen([(kid, {'m_deletion': [dead, kid]})])
    assert S.header_hits(g, [dead], alive=set()) == []          # owner itself deleted
