"""change_type must move the instance's header parents to the new type (c3x-opusjudge 2026-11-23).
Before: the record pointed at the new type but ElementParents m_deletion / m_appearanceParents still named the OLD type
(2020 Autodesk Residential door 147540: 59780 kept after the change to 59772), so deleting or purging the old, now unused
type would delete the instance with it. Synthetic test of _hdr_swap_id, plus the real door when the local sample exists."""
import os, struct, subprocess, sys, tempfile
os.environ['RVTBALLET_CHANGETYPE_RESEARCH'] = '1'      # change_type is research-only since 2026-11-28 (stale geometry, VM); this test exercises the op's own guards/machinery
import pytest

R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path.insert(0, R)
from rvtballet import edit


def _hdr(lists, W=8):
    h = bytearray(b'\x00' * 6); log = []
    for n, ids in lists:
        o = len(h); h += struct.pack('<I', len(ids)) + b''.join(i.to_bytes(W, 'little', signed=True) for i in ids)
        log.append(('ElementParents.' + n, o, len(h), None))
    return bytes(h), log


def _lists(h, log, W=8):
    out = {}
    for n, o, e, v in log:      # offsets of the ORIGINAL header; lists keep their length here (swap, no duplicate)
        c = struct.unpack_from('<I', h, o)[0]; out[n.split('.')[1]] = [int.from_bytes(h[o + 4 + j * W:o + 4 + (j + 1) * W], 'little', signed=True) for j in range(c)]
    return out


@pytest.mark.parametrize('W', [4, 8])
def test_swap_old_type_for_new_sorted(W):
    h, log = _hdr([('m_deletion', [30, 59780, 118390, 146497, 147540, 167028]), ('m_regenOnly', [138096, 146470]),
                   ('m_appearanceParents', [30, 59780, 146470, 167028])], W)
    nh = edit._hdr_swap_id(h, log, 59780, 59772, W)
    L = _lists(nh, log, W)
    assert L['m_deletion'] == [30, 59772, 118390, 146497, 147540, 167028]
    assert L['m_appearanceParents'] == [30, 59772, 146470, 167028] and L['m_regenOnly'] == [138096, 146470]


def test_no_list_names_old_type():
    h, log = _hdr([('m_deletion', [30, 147540])])
    assert edit._hdr_swap_id(h, log, 59780, 59772, 8) is None


SRC = os.path.expanduser('~/rvt-research/corpus/2020/20_Residential_Sample_Project.rvt')


@pytest.mark.skipif(not os.path.exists(SRC), reason='local Autodesk Residential 2020 sample not present')
def test_real_door_header_follows_type():
    env = dict(os.environ, RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_ENABLE_CHANGETYPE='1', RVTBALLET_CHANGETYPE_ANY_YEAR='1', RVTBALLET_CHANGETYPE_DERIVED_INST='1', RVTBALLET_CHANGETYPE_JOINED='1', RVTBALLET_CHANGETYPE_HOSTED='1')
    code = ("import sys,os; sys.path.insert(0,%r); sys.path.insert(0,os.path.expanduser('~/rvt-research/write-lab')); sys.path.insert(0,%r)\n"
            "from rvtballet import edit; import rvtgen, rvt_parents_check as P\n"
            "nb=edit.apply(open(%r,'rb').read(),[edit.validate_op({'op':'change_type','eid':147540,'type_eid':59772})]); o=%r; open(o,'wb').write(nb)\n"
            "g=rvtgen.Gen(o); T=g.template(147540)\n"
            "for n,a,b,v in T['hlog']:\n"
            "  if n in ('ElementParents.m_deletion','ElementParents.m_appearanceParents'): print(n, sorted(P.list_bytes(T['hdr'],a,b,g.W)))\n")
    with tempfile.TemporaryDirectory() as d:
        r = subprocess.run([sys.executable, '-c', code % (R, os.path.join(R, 'tools'), SRC, os.path.join(d, 'o.rvt'))],
                           capture_output=True, text=True, env=env, timeout=1500)
    lines = [l for l in r.stdout.splitlines() if l.startswith('ElementParents.')]
    assert len(lines) == 2, r.stdout[-500:] + r.stderr[-500:]
    assert all('59772' in l and '59780' not in l for l in lines), lines


D = os.path.expanduser('~/c2x-diff/c1xeid')


@pytest.mark.skipif(not os.path.exists(D + '/base.rvt'), reason='local Revit-made pair c1xeid (HVAC 2024) not present')
def test_set_type_eid_header_equals_revit():
    # Revit pair c1xeid: symbol 579392 'Arrow Type' 579117 -> 579118; Revit also swaps the id in the symbol's header m_deletion
    code = ("import sys,os; sys.path[:0]=[%r, os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research'), os.path.expanduser('~/rvt-research/edit-lab')]\n"
            "from rvtballet import edit; import rvtgen\n"
            "B=%r; buf=open(B,'rb').read(); g=rvtgen.Gen(B); log=g.e.trace(579392)[3]\n"
            "k=[j for j,l in enumerate(log) if l[1]=='NamedParam.m_elemId' and edit._eid_val(l[4])==579117][0]\n"
            "pid=next(edit._eid_val(log[j][4]) for j in range(k,min(k+12,len(log))) if log[j][1]=='NamedParam.m_paramId')\n"
            "o=%r; open(o,'wb').write(edit.apply_full(buf,[edit.validate_op({'op':'set_type_eid','eid':579392,'pid':pid,'target':579118})])[0])\n"
            "print('EQ', bytes(rvtgen.Gen(o).template(579392)['hdr']) == bytes(rvtgen.Gen(%r).template(579392)['hdr']))\n")
    env = dict(os.environ, RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_ENABLE_TYPEEID='1', RVT_GEOM='1')
    with tempfile.TemporaryDirectory() as d:
        r = subprocess.run([sys.executable, '-c', code % (R, D + '/base.rvt', os.path.join(d, 'o.rvt'), D + '/after.rvt')], capture_output=True, text=True, env=env, timeout=2400)
    assert 'EQ True' in r.stdout, r.stdout[-400:] + r.stderr[-600:]
