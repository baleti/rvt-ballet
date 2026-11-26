"""c2x-rvtwrite 37/39: set_string Comments to a value and back to the original through the edit engine must leave every CFB stream byte-equal or equal after decompression (only compression/layout may differ), and parameter readback of all other elements unchanged. Encodings: BMP text, newline, tab, 3000 chars round-trip exactly; emoji and NUL are refused cleanly. Autodesk 2024 Construction template; skips when absent."""
import os, sys, tempfile
os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'; os.environ['RVT_CORE_NOCACHE'] = '1'
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path[:0] = [os.path.expanduser(p) for p in ('~/rvt-research', '~/rvt-research/write-lab')]
S = next((p for p in (os.path.expanduser('~/rvt-research/corpus/2024/71_Construction-DefaultMetric.rte'), os.path.expanduser('~/rvtfix/corpus/2024/71_Construction-DefaultMetric.rte')) if os.path.exists(p)), None)
if not S: print('skip'); sys.exit(0)
import rvt_params, cfb, rvtw, wlpart
from rvtballet import edit
buf = open(S, 'rb').read(); g = lambda x: (x.get('params', x) if isinstance(x, dict) else {})
P0 = rvt_params.params(S); E = next(e for e, d in P0.items() if g(d).get('Comments') == '')
op = lambda v: edit.validate_op({'op': 'set_string', 'eid': E, 'param': 'Comments', 'value': v})
def params(b):
    q = tempfile.mkdtemp() + '/x.rte'; open(q, 'wb').write(b); return rvt_params.params(q)
def same_content(a, b):
    A = cfb.CFB(a).streams(); B = cfb.CFB(b).streams(); assert set(A) == set(B), 'stream set changed'
    for k in A:
        if A[k].data == B[k].data: continue
        if k.startswith('Partitions/'):
            ma = wlpart.Partition(rvtw.Stream(A[k].data)).mem; mb = wlpart.Partition(rvtw.Stream(B[k].data)).mem
            assert len(ma) == len(mb) and all(bytes(x['raw']) == bytes(y['raw']) for x, y in zip(ma, mb)), 'decompressed members differ in ' + k
        else: assert bytes(rvtw.Stream(A[k].data).payload) == bytes(rvtw.Stream(B[k].data).payload), 'decompressed content differs in ' + k
o1, _ = edit.apply_full(buf, [op('TMPx')]); assert o1 != buf
o2, _ = edit.apply_full(o1, [op('')]); same_content(buf, o2)
P2 = params(o2); assert not [e for e in P0 if e not in P2 or g(P0[e]) != g(P2[e])], 'param readback differs after edit-and-back'
for v in ('Ünï çödé ß € 100', '日本語テスト', 'line1\nline2', 'a\tb', 'x' * 3000):
    o, _ = edit.apply_full(buf, [op(v)]); P = params(o)
    assert g(P[E]).get('Comments') == v, repr(v)[:30]
    assert not [e for e in P0 if e != E and (e not in P or g(P0[e]) != g(P[e]))], 'neighbour changed for ' + repr(v)[:30]
for v in ('a\U0001F600b', 'a\x00b'):
    try: edit.validate_op({'op': 'set_string', 'eid': E, 'param': 'Comments', 'value': v}); edit.apply_full(buf, [op(v)]); raise SystemExit('must be refused: ' + repr(v))
    except edit.EditError: pass
print('OK')
