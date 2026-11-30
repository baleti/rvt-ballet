"""c4x-opusyears 237: loadable family rename (opt-in RVTBALLET_ENABLE_FAMRENAME=1). Revit renames a family in exactly two records,
FamilyBase.m_name and FamilySurrogateBase.m_name of its same-partition FamilySurrogate (strict VM twin j237, 2025 template, with a
decoded and raw name-holder count identical to Revit's own twin). Checks on the Autodesk 2025 Construction template (family 299184,
surrogate 299518): the field is refused by default; with the opt-in the product save_as is accepted, the bytes equal apply_full, both
names are new, the source is untouched; a duplicate family name (case variant), a non-family element and a wrong match are refused with
no output; a tampered surrogate read-back is refused. Fails before the fix (field not writable). Skips when the sample is absent."""
import os, sys, tempfile, shutil
H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.expanduser('~/rvt-research/corpus/2025/74_Construction-DefaultMetric.rte')
if not os.path.exists(SRC): print('skip: sample absent'); sys.exit(0)
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', RVT_GEOM='1'); os.environ.pop('RVTBALLET_ENABLE_FAMRENAME', None)
sys.path[:0] = [H, os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research')]
from rvtballet import save, edit
import rvt_xcache
FAM, SUR = 299184, 299518
d = tempfile.mkdtemp(prefix='c237-'); F = d + '/src.rte'; shutil.copy(SRC, F)
b0 = open(F, 'rb').read(); v = 'c237 fam'; op = {'op': 'set_string', 'eid': FAM, 'field': 'FamilyBase.m_name', 'value': v}
bad = 0
def refused(o, what, dst):
    global bad
    ss = save.SaveSessions()
    try:
        save.add_edit(ss, 'm', F, edit.validate_op(dict(o))); save.save_as(ss, 'm', F, dst); print('FAIL accepted:', what); bad += 1
    except Exception as e: print('refused (%s) | %s' % (what, str(e)[:110]))
    finally: [x.close() for x in ss.docs.values()]
    if os.path.exists(dst): print('FAIL output written:', what); bad += 1
try:
    try: edit.validate_op(dict(op)); print('FAIL default accepted the field'); bad += 1
    except edit.EditError as e: print('default refused |', str(e)[:80])
    os.environ['RVTBALLET_ENABLE_FAMRENAME'] = '1'
    r0 = rvt_xcache.get_x(F)['recs']
    other = next(w['fields']['m_name'] for k, w in r0.items() if k[1] == 'Family' and k[0] != FAM and w['fields'].get('m_name'))
    refused(dict(op, value=other.upper() if other.upper() != other else other.lower()), 'duplicate family name, case variant', d + '/dup.rte')
    refused(dict(op, eid=407), 'not a family', d + '/nf.rte')
    refused(dict(op, match='not its name'), 'wrong match', d + '/wm.rte')
    dst = d + '/out.rte'; ss = save.SaveSessions()
    try:
        save.add_edit(ss, 'm', F, edit.validate_op(dict(op))); save.save_as(ss, 'm', F, dst); print('save_as accepted')
    except Exception as e: print('FAIL save_as refused |', type(e).__name__, str(e)[:200]); bad += 1
    finally: [x.close() for x in ss.docs.values()]
    if open(F, 'rb').read() != b0: print('FAIL source changed'); bad += 1
    if os.path.exists(dst):
        out = open(dst, 'rb').read(); ref = edit.apply_full(b0, [edit.validate_op(dict(op))])[0]
        print('bytes equal apply_full:', out == ref); bad += 0 if out == ref else 1
        r = rvt_xcache.get_x(dst)['recs']
        fn = [w['fields'].get('m_name') for k, w in r.items() if k == (FAM, 'Family')]; sn = [w['fields'].get('m_name') for k, w in r.items() if k == (SUR, 'FamilySurrogate')]
        print('family', fn, 'surrogate', sn); bad += 0 if (fn == [v] and sn == [v]) else 1
        ch = [k for k in r0 if k in r and r0[k] != r[k]]
        print('changed records', ch); bad += 0 if sorted(ch) == sorted([(FAM, 'Family'), (SUR, 'FamilySurrogate')]) else 1
        try: save._copair_readback(b0, out, [(SUR, FAM, 'not the new name')]); print('FAIL tampered read-back accepted'); bad += 1
        except Exception as e: print('tampered read-back refused |', str(e)[:100]); bad += 0 if 'read-back failed' in str(e) else 1
    else: bad += 1
finally:
    shutil.rmtree(d, ignore_errors=True)
assert bad == 0, bad
print('ok')
