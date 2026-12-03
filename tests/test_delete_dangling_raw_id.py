"""c2x-opusadds q85: a delete must not leave the deleted id in a list the delete engine does not update. Found on the Autodesk rst_basic 2023
sample: our old TextNote ADD (edit-lab add_text before rvt-research 4864912) also listed the note in its owner view's ElementParents.m_deletion;
deleting that note left id 1480130 there (q82). Revit's own witness (q83w) lists no TextNote there. The product delete now refuses any deleted
id >= 65536 whose raw bytes remain in a decoded partition, when RVTBALLET_DANGLING_CHECK=1 (opt-in: ~3-13% coincidental raw hits on samples).
Needs local files derived from the Autodesk sample (RVT_Q85_OLDADD: old text ADD output; RVT_Q85_NEWADD: fixed ADD output); skips when absent."""
import os, subprocess, sys, hashlib, pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
OLD = os.path.expanduser(os.environ.get('RVT_Q85_OLDADD', '~/c2x-opusadds-work/t23/t1.rvt'))
NEW = os.path.expanduser(os.environ.get('RVT_Q85_NEWADD', '~/c2x-opusadds-work/q86/t2.rvt'))
CLI = os.path.join(os.path.dirname(__file__), '..', 'rvt-ballet')
ENV = {**os.environ, 'RVTBALLET_ENABLE_DELETE': '1', 'RVTBALLET_DELETE_ANY': '1', 'RVTBALLET_EDIT_BACKEND': 'rvtedit',
       'RVTBALLET_DROP_EMPTY_MEMBERS': '1', 'RVT_CORE_NOCACHE': '1', 'RVTBALLET_DANGLING_CHECK': '1'}


def _run(src, out, env):
    return subprocess.run([CLI, 'edit', src, '--delete', '1480130', '-o', str(out)], capture_output=True, text=True, timeout=3000, env=env)


def test_small_ids_skipped():
    from rvtballet import edit
    os.environ['RVTBALLET_DANGLING_CHECK'] = '1'
    try: edit._check_no_dangling(b'not a cfb at all', [91, 185])      # below DANGLING_MIN_ID: no read at all
    finally: os.environ.pop('RVTBALLET_DANGLING_CHECK', None)
    edit._check_no_dangling(b'not a cfb at all', [1480130])      # default off: no read at all


@pytest.mark.skipif(not os.path.exists(OLD), reason='local old text ADD output not present')
def test_delete_of_old_text_add_refused(tmp_path):
    h = hashlib.sha256(open(OLD, 'rb').read()).hexdigest(); out = tmp_path / 'o.rvt'
    r = _run(OLD, out, ENV)
    assert r.returncode != 0 and not out.exists(), (r.stdout[-400:], r.stderr[-400:])
    assert 'still referenced' in r.stdout + r.stderr, (r.stdout[-400:], r.stderr[-400:])
    assert hashlib.sha256(open(OLD, 'rb').read()).hexdigest() == h
    # engine level, rule off: apply_full returns the dangling output (the q82 file); the CLI verify also refuses it on this file, the rule is the
    # earlier, cheaper barrier and the only one in lab paths that call apply_full directly
    from rvtballet import edit
    old = {k: os.environ.get(k) for k in ENV}; os.environ.update({**ENV, 'RVTBALLET_DANGLING_CHECK': '0'})
    try:
        o, gone = edit.apply_full(open(OLD, 'rb').read(), [edit.validate_op({'op': 'delete', 'eid': 1480130})])
        assert 1480130 in gone
        with pytest.raises(edit.EditError, match='still referenced'): os.environ['RVTBALLET_DANGLING_CHECK'] = '1'; edit._check_no_dangling(o, gone)
    finally:
        for k, v in old.items():
            if v is None: os.environ.pop(k, None)
            else: os.environ[k] = v


@pytest.mark.skipif(not os.path.exists(NEW), reason='local fixed text ADD output not present')
def test_delete_of_fixed_text_add_accepted():
    # engine level: the rule accepts the VM-PASS delete (q86j d2); the product CLI still refuses it in its read-back verify (queue q87)
    from rvtballet import edit
    old = {k: os.environ.get(k) for k in ENV}; os.environ.update(ENV)
    try:
        o, gone = edit.apply_full(open(NEW, 'rb').read(), [edit.validate_op({'op': 'delete', 'eid': 1480130})])
        assert 1480130 in gone and o
    finally:
        for k, v in old.items():
            if v is None: os.environ.pop(k, None)
            else: os.environ[k] = v
