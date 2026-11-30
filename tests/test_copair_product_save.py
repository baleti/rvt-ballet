"""c4x-opusyears 227: the default type+FamSymSurrogate co-rename (COPAIR_YEARS 2020-2026, strict VM twins j208/j210) was only ever produced
through edit.apply_full; the PRODUCT save_as refused it ('2 differences outside the declared edit': el:408 + record_identity ids [408]),
so every type rename on a type with a surrogate failed at SAVE. The save path now declares the surrogate after a strict read-back.
Checks on the Autodesk 2025 Construction template (type 407, surrogate 408): save_as accepted, saved bytes equal the apply_full output
(the VM-judged writer bytes), both names new, source untouched; a read-back expecting another name is refused. Fails before the fix
(save_as raises VerifyFailed). Skips when the sample is absent."""
import os, sys, tempfile, shutil
H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.expanduser('~/rvt-research/corpus/2025/74_Construction-DefaultMetric.rte')
if not os.path.exists(SRC): print('skip: sample absent'); sys.exit(0)
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', RVT_GEOM='1')
sys.path[:0] = [H, os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research')]
from rvtballet import save, edit
import rvt_xcache
d = tempfile.mkdtemp(prefix='c227-'); F = d + '/src.rte'; shutil.copy(SRC, F); dst = d + '/out.rte'
b0 = open(F, 'rb').read(); v = 'c227 product 2025'; op = {'op': 'set_string', 'eid': 407, 'field': 'SymbolInfo.m_name', 'value': v}
bad = 0
try:
    ss = save.SaveSessions()
    try:
        save.add_edit(ss, 'm', F, edit.validate_op(dict(op)))
        save.save_as(ss, 'm', F, dst); print('save_as accepted')
    except Exception as e: print('FAIL save_as refused |', type(e).__name__, str(e)[:160]); bad += 1
    finally: [x.close() for x in ss.docs.values()]
    if open(F, 'rb').read() != b0: print('FAIL source changed'); bad += 1
    if os.path.exists(dst):
        out = open(dst, 'rb').read(); ref = edit.apply_full(b0, [edit.validate_op(dict(op))])[0]
        print('bytes equal apply_full:', out == ref); bad += 0 if out == ref else 1
        r = rvt_xcache.get_x(dst)['recs']
        tn = [((w['fields'].get('m_symbolInfo') or {}).get('obj') or {}).get('m_name') for k, w in r.items() if k[0] == 407 and k[1] != 'FamSymSurrogate']
        sn = [w['fields'].get('m_name') for k, w in r.items() if k == (408, 'FamSymSurrogate')]
        print('type', tn, 'surrogate', sn); bad += 0 if (tn == [v] and sn == [v]) else 1
        try: save._copair_readback(b0, out, [(408, 407, 'not the new name')]); print('FAIL tampered read-back accepted'); bad += 1
        except Exception as e: print('tampered read-back refused |', str(e)[:100]); bad += 0 if 'read-back failed' in str(e) else 1
    else: bad += 1
finally:
    shutil.rmtree(d, ignore_errors=True)
assert bad == 0, bad
print('ok')
