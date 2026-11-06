"""PROPOSED gate rule (c7x-fam2020 items 54/55): with an edit declared, the partition members whose decompressed bytes differ must equal the
writer-declared manifest['dirty_members'] ({stream: [member idx]}). Prototype: 12 of 12 container-clean undeclared 1-bit flips on the
2024 writer scene show up as exactly the flipped member. xfail until RvtAdapter implements the check and the writer emits the field."""
import os, sys, random, pytest
import savegate as sg
from savegate.adapters import RvtAdapter
WL = os.path.expanduser('~/rvt-research/write-lab')
RTE = WL + '/scenes/classtests/2024_writer_cols2.rte'
pytestmark = pytest.mark.skipif(not os.path.exists(RTE), reason='write-lab scene absent (local only)')


@pytest.mark.xfail(reason='dirty_members check not implemented in RvtAdapter', strict=False)
@pytest.mark.parametrize('seed', range(12))
def test_flip_outside_declared_members_refused(tmp_path, seed):
    sys.path.insert(0, WL); import cfb, rvtw, wlpart
    from savegate.rvt_elements import elements
    from test_savegate import cfg
    buf = open(RTE, 'rb').read(); p = tmp_path / 'x.rte'; p.write_bytes(buf)
    rnd = random.Random(seed); c = cfb.CFB(buf); k = next(k for k in c.streams() if k.startswith('Partitions/'))
    st = rvtw.Stream(c.streams()[k].data); P = wlpart.Partition(st)
    j = rnd.choice([i for i, m in enumerate(P.mem) if m['hs'] == P.hs and len(m['raw']) > 64]); m = P.mem[j]
    m['raw'][rnd.randrange(len(m['raw']))] ^= 1 << rnd.randrange(8); m['dirty'] = True
    c.streams()[k].data = st.build(P.rebuild()); cfb.write(c, str(tmp_path / 'm.bin')); mod = open(tmp_path / 'm.bin', 'rb').read()
    ids = sorted(elements(buf))
    doc = sg.open_doc(str(p), RvtAdapter(elements_fn=elements), cfg())
    other = (j + 1) % len(P.mem)
    with pytest.raises(sg.VerifyFailed):
        sg.save(doc, mod, {'modified': ['el:%d' % ids[0]], 'dirty_members': {k: [other]}})      # the writer says it rebuilt a different member
