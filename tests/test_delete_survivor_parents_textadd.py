"""c2x-opusadds q82/q85: deleting our old TextNote ADD (edit-lab add_text before rvt-research 4864912 also listed the note in its owner view's
ElementParents.m_deletion) left id 1480130 in that view header (Autodesk rst_basic 2023 sample). The product save gate survivor_parents must flag
that output and accept the delete of the fixed ADD (Revit 2023 VM PASS, q86j d2). Uses local files derived from the Autodesk sample; skips when absent."""
import os, sys, pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
W = os.path.expanduser(os.environ.get('RVT_Q82_WORK', '~/c2x-opusadds-work'))
OLD = (os.path.join(W, 't23/t1.rvt'), os.path.join(W, 'q82/dlt.rvt'))
NEW = (os.path.join(W, 'q86/t2.rvt'), os.path.join(W, 'q86/d2.rvt'))


@pytest.mark.skipif(not all(map(os.path.exists, OLD + NEW)), reason='local q82/q86 files not present')
def test_survivor_parents_flags_old_text_add_delete():
    from rvtballet import save
    hits = save.survivor_parents(open(OLD[0], 'rb').read(), open(OLD[1], 'rb').read())
    assert (1382180, 'm_deletion', 1480130) in [tuple(h[:3]) for h in hits], hits
    assert save.survivor_parents(open(NEW[0], 'rb').read(), open(NEW[1], 'rb').read()) == []
