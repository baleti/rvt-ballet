"""rvt_survivor_parents.header_hits: a surviving element whose header parent list names a deleted id is reported;
headers of deleted elements and lists without deleted ids are not (synthetic partition bytes, fake decoder).
Revit's own deletes (17 VM-made twins, 296 deleted ids) leave 0 such survivors; Revit deletes such children on load."""
import os, struct, sys, types

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools'))
import rvt_survivor_parents as S

W = 8; EHT = b'\x13\x05'


def _hdr(eid, body):
    blob = EHT + body
    return eid.to_bytes(W, 'little') + struct.pack('<I', len(blob)) + blob + b'\0\0\0\0'


def _gen(headers, parents):
    bj = bytearray(b''.join(_hdr(e, b) for e, b in headers)) + b'\xff' * 16

    class Dec:
        log = []; trace = False
        def record(self, buf, at, flag):
            eid = int.from_bytes(buf[at + 4:at + 4 + W], 'little')
            self.log = [(0, 'ElementParents.' + k, 0, 0, ' '.join('EID(%d)' % i for i in v)) for k, v in parents.get(eid, {}).items()]
    dec = Dec()
    return types.SimpleNamespace(W=W, bj=bytes(bj), EHT=EHT, e=types.SimpleNamespace(m=types.SimpleNamespace(dec=dec)))


def test_survivor_naming_deleted_parent_reported():
    dead, kid, other = 573386, 585317, 600000
    g = _gen([(kid, dead.to_bytes(W, 'little')), (other, b'\0' * 8)], {kid: {'m_deletion': [dead, kid]}, other: {'m_deletion': [other]}})
    assert S.header_hits(g, [dead], alive={kid, other}) == [(kid, 'm_deletion', dead)]


def test_deleted_owner_and_clean_lists_not_reported():
    dead, kid = 573386, 585317
    g = _gen([(kid, dead.to_bytes(W, 'little'))], {kid: {'m_regenOnly': [12], 'm_deletion': [kid]}})
    assert S.header_hits(g, [dead], alive={kid}) == []          # raw hit, but no parent list names the deleted id
    assert S.header_hits(g, [dead], alive=set()) == []          # owner itself deleted
