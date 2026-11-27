from rvtsheets.annot import tag_of_link_room


class _F:
    def __init__(self, recs): self.recs_ = recs
    def rec(self, e): return self.recs_.get(e)


def test_room_tag_of_linked_room_is_skipped(monkeypatch):
    # 2024 Snowdon E205: m_taggedRoomElemId.m_linkInstOrHostId = 1362762 (RvtLinkInstance), linked room 830909 not in this file
    f = _F({1362762: {'class': 'RvtLinkInstance', 'fields': {}}, 1524692: {'class': 'RoomElem', 'fields': {}}})
    assert tag_of_link_room(f, 1362762)
    assert not tag_of_link_room(f, 1524692)
    monkeypatch.setenv('RVT_TAG_LINKROOM_SKIP', '0')
    assert not tag_of_link_room(f, 1362762)
