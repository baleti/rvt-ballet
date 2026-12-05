"""c2x-opusadds q78: manifest['members_dropped'] = {stream: [source member idx]} lets a delete DROP the partition members it emptied (an empty member is
Revit CorruptModel, VM c2x-q62j). The gate realigns the source members, keeps every other member check, and leaves frames to frame_model.
Pairs (local files derived from Autodesk samples; skip when absent):
- q81: Snowdon HVAC 2025 + our TextNote ADD, delete with 1 dropped member: Revit 2025 VM PASS (q81j) -> accepted.
- negative: the q81 output with one more NON-empty member dropped and declared -> refused (untouched elements lost).
- undeclared drop and a wrong declared index -> refused."""
import os, sys, hashlib, pytest
import savegate as sg
from savegate.adapters import RvtAdapter
WL = os.path.expanduser('~/rvt-research/write-lab')
H = os.path.expanduser
GOOD = (H('~/c4x-opusadds-work/q126/one.rvt'), H('~/c2x-opusadds-work/q81/dlt.rvt'), 1544330)


def _align(a, b):
    """(members_dropped, dirty_members) in the writer's convention: source indices dropped, output indices changed"""
    sys.path.insert(0, WL); import cfb, rvtw, wlpart
    sa, sb = cfb.CFB(a).streams(), cfb.CFB(b).streams(); drop, dirty = {}, {}
    for k in sa:
        if not k.startswith('Partitions/') or sa[k].data == sb[k].data: continue
        PA, PB = wlpart.Partition(rvtw.Stream(sa[k].data)), wlpart.Partition(rvtw.Stream(sb[k].data))
        A = [bytes(m['raw']) for m in PA.mem]; B = [bytes(m['raw']) for m in PB.mem]
        CA = [bytes(PA.st.payload[m['pos']:m['end']]) for m in PA.mem]; CB = [bytes(PB.st.payload[m['pos']:m['end']]) for m in PB.mem]
        n = len(A) - len(B); i = j = 0; dr = []; dt = []
        while i < len(A):
            if j < len(B) and A[i] == B[j]:
                if CA[i] != CB[j]: dt.append(j)      # same raw, re-deflated: the writer declares it dirty too
                i += 1; j += 1; continue
            if len(dr) < n and (j >= len(B) or A[i + 1:i + 1 + 3] == B[j:j + 3] or len(B[j]) > 0 and A[i] not in B): dr.append(i); i += 1; continue
            dt.append(j); i += 1; j += 1
        if dr: drop[k] = dr
        dirty[k] = dt
    return drop, dirty


def _save(tmp_path, pair, mutate=None):
    from savegate.rvt_elements import elements
    from test_savegate import cfg
    s, o, eid = pair; a, b = open(s, 'rb').read(), open(o, 'rb').read()
    p = tmp_path / 'x.rvt'; p.write_bytes(a)
    drop, dirty = _align(a, b)
    mf = {'deleted': ['el:%d' % eid], 'members_dropped': drop, 'dirty_members': dirty}
    if mutate: mutate(mf)
    doc = sg.open_doc(str(p), RvtAdapter(elements_fn=elements), cfg())
    sg.save(doc, b, mf)
    return hashlib.sha256(p.read_bytes()).hexdigest() == hashlib.sha256(b).hexdigest()


def _drop_one_more(buf, k, i):
    """the q81 output with source-aligned member i of stream k ALSO dropped (it holds untouched elements), rebuilt as write-lab drop_empty_members does"""
    sys.path.insert(0, WL); import cfb, rvtw, wlpart, wledit, io, tempfile
    c = cfb.CFB(buf); e = c.streams()[k]; st = rvtw.Stream(e.data)
    hs = [h for h in (16, 20) if wlpart.Partition(st, hs=h).rebuild() == st.payload][0]
    P = wlpart.Partition(st, hs=hs); assert len(P.mem[i]['raw']) > 0; P.drop_member(i); pl = P.rebuild()
    pl = wledit._shrinkpad(pl, st, partition=True)
    if len(pl) > st.full * rvtw.PAGE_PAYLOAD + getattr(st, 'cap_last', 0): pl += b'\0' * ((-len(pl)) % rvtw.PAGE_PAYLOAD)
    e.data = st.build(pl, keep_spare=False)
    with tempfile.TemporaryDirectory() as d:
        f = os.path.join(d, 'o.rvt'); cfb.write(c, f); return open(f, 'rb').read()


@pytest.mark.skipif(not all(map(os.path.exists, GOOD[:2])), reason='local q81 pair absent')
def test_drop_of_member_with_untouched_elements_refused(tmp_path):
    """declared drop of a NON-empty member (vendor elements inside): the element view must miss them and refuse"""
    from savegate.rvt_elements import elements
    from test_savegate import cfg
    s, o, eid = GOOD; a, b = open(s, 'rb').read(), open(o, 'rb').read()
    drop, dirty = _align(a, b); k = next(iter(drop)); d0 = drop[k][0]
    j = d0 + 3; bad = _drop_one_more(b, k, j - 1)      # output index j-1 == source index j (one member before it was dropped)
    p = tmp_path / 'x.rvt'; p.write_bytes(a)
    mf = {'deleted': ['el:%d' % eid], 'members_dropped': {k: sorted(drop[k] + [j])}, 'dirty_members': dirty}
    doc = sg.open_doc(str(p), RvtAdapter(elements_fn=elements), cfg())
    with pytest.raises(sg.VerifyFailed): sg.save(doc, bad, mf)
    assert hashlib.sha256(p.read_bytes()).hexdigest() == hashlib.sha256(a).hexdigest()


@pytest.mark.skipif(not all(map(os.path.exists, GOOD[:2])), reason='local q81 pair absent')
def test_undeclared_or_wrong_drop_refused(tmp_path):
    with pytest.raises(sg.VerifyFailed): _save(tmp_path, GOOD, lambda m: m.pop('members_dropped'))
    def wrong(m):
        k = next(iter(m['members_dropped'])); m['members_dropped'][k] = [m['members_dropped'][k][0] + 1]
    with pytest.raises(sg.VerifyFailed): _save(tmp_path, GOOD, wrong)


@pytest.mark.skipif(not all(map(os.path.exists, GOOD[:2])), reason='local q81 pair absent')
def test_vm_passed_drop_accepted(tmp_path):
    assert _save(tmp_path, GOOD)
