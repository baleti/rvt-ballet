import os, re


def test_headloc_rule_keeps_offset_for_leader_tags():
    # P103 / P404 stair tags (m_bLeader 1) print at head + m_tagOffset in Revit 2024; P402 tag 109 (no leader) at the head location.
    # Guard the rule text in annot.Tags (the record walk needs a real model, covered by the sheet A/B).
    src = open(os.path.join(os.path.dirname(__file__), '..', 'rvtsheets', 'annot.py')).read()
    m = re.search(r"if headloc and os.environ.get\('RVT_TAG_HEADLOC_NOOFF', '1'\) == '1'(.*): off = None", src)
    assert m and "m_bLeader" in m.group(1)
