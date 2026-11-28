"""Every ADD writer in tools/ runs the header parents gate (rvt_parents_check.gate / check) or commits through
rvt_layout_guard.atomic_commit, which runs it (c3x-opusjudge 2026-11-23: a new element with dangling or duplicated
header parents was silently dropped by Revit 2026). Static check over the tool sources; no model files."""
import os, re

T = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools')
WRITERS = ['rvt_add_clone.py', 'rvt_aw_auto.py', 'rvt_add_level_gen.py', 'rvt_add_level_gen4.py', 'rvt_add_grid_gen.py',
           'rvt_add_grid_gen4.py', 'rvt_add_text_gen.py', 'rvt_add_sheet_gen.py', 'rvt_add_view_replay.py', 'rvt_add_floor_gen.py',
           'rvt_add_column_gen3.py', 'rvt_dup_type_gen.py', 'rvt_mat_add_gen.py', 'rvt_add_link.py', 'rvt_dup_owner_type.py']


def test_every_add_writer_is_gated():
    lg = open(os.path.join(T, 'rvt_layout_guard.py')).read()
    assert 'rvt_parents_check' in lg.split('def atomic_commit', 1)[1], 'atomic_commit lost its parents gate'
    ungated = []
    for f in WRITERS:
        p = os.path.join(T, f)
        if not os.path.exists(p): continue
        s = open(p).read()
        if not (re.search(r'rvt_parents_check', s) or re.search(r'\batomic_commit\(', s)): ungated.append(f)
    assert not ungated, ungated
