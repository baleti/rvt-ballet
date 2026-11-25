"""tags of rooms / elements in a relative-path link (not loaded, as vg/linkdraw assumes) are not drawn (Revit 2024 PDF Snowdon Plumbing
P402: the 'Electrical' room tags of the Electrical model link are absent)"""
import os, sys, types, collections
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets import annot

LINK, LSYM, TAG = 50, 51, 60


class _F:
    def __init__(self, relative): self.relative = relative
    def eid(self, x): return x
    def rec(self, i, *a):
        if i == TAG: return {'class': 'RoomTag', 'fields': {'m_point': [0, 0, 0], 'm_symbolId': 7, 'm_taggedRoomElemId': {'m_linkInstOrHostId': LINK}}}
        if i == LINK: return {'class': 'RvtLinkInstance', 'id': LINK, 'fields': {'m_pInstanceInfo': {'m_symbolId': LSYM}}}
        if i == LSYM: return {'class': 'RvtLinkSymbol', 'fields': {'m_relative': self.relative}}
        return None
    def recs(self, c): return [self.rec(LINK)] if c == 'RvtLinkInstance' else []


def _tags(relative):
    t = annot.Tags.__new__(annot.Tags); t.f = _F(relative)
    t.d = types.SimpleNamespace(stats=collections.Counter(), _vis_elems=None)
    return t


def test_relative_link_tag_hidden():
    t = _tags(1)
    assert t.tag(TAG, None, None, 1.0, None) == [] and t.d.stats['tag_unloaded_link'] == 1


def test_absolute_link_tag_not_hidden_by_rule():
    t = _tags(0)
    try: t.tag(TAG, None, None, 1.0, None)
    except Exception: pass                                   # the rest of the tag pipeline needs a real file; only the gate matters
    assert t.d.stats['tag_unloaded_link'] == 0
