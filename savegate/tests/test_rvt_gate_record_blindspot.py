"""KNOWN ESCAPE (c4x-perf item 87): with an edit declared, the RVT gate tolerates every Partitions/* stream change and relies on the element view
(decoded fields/params/geometry). A 1-bit flip in record bytes the reader does not decode (container CRC/ECC/frames rebuilt) changes no element, so it passes.
CLOSED 11-14 (c7x-fam2020, RvtAdapter._record_identity: undeclared H/R/Z records and their A/stamp fields must be byte-identical for a modify-only edit): before the rule 35 of 40 seeds were accepted, after it 0 of 40 (40/40 refused). Originally: measured 11 of 12 random flips on the 2024 writer scene (c7x-fam2020 11-14, seeds 0..39: 35 of 40 accepted; seed 0 passes by luck, so the xpass is not a fix). xfail until the element view hashes raw record bytes (needs an element->byte-span map)."""
import os, sys, random, pytest
import savegate as sg
from savegate.adapters import RvtAdapter
WL = os.path.expanduser('~/rvt-research/write-lab')
RTE = WL + '/scenes/classtests/2024_writer_cols2.rte'
pytestmark = pytest.mark.skipif(not os.path.exists(RTE), reason='write-lab scene absent (local only)')

@pytest.mark.parametrize('seed', range(8))
def test_undeclared_record_bitflip_is_rejected(tmp_path, seed):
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
    with pytest.raises(sg.VerifyFailed): sg.save(doc, mod, {'modified': ['el:%d' % ids[0]]})    # a different element declared
