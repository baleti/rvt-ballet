"""Optional curves and masking surfaces are retained in a detail family's saved geometry."""
from types import SimpleNamespace

import numpy as np
import pytest

from rvtsheets.scene import Walker, ViewCtx


@pytest.mark.parametrize('enabled', [True, False])
def test_optional_mask_and_curves(monkeypatch, enabled):
    if not enabled:
        monkeypatch.setenv('RVT_DETAIL_VISIBILITY', '0')
    classes = {1: 'Geometry', 2: 'GLine'}
    reader = SimpleNamespace(eid=int, tagname=classes.get)
    walker = Walker(reader, ViewCtx([0, 0, 1], kind='drafting'))
    walker._col = SimpleNamespace(handles={}, deref=lambda n: n)
    masks = []
    monkeypatch.setattr(walker, '_fills_from_faces',
                        lambda geo, *args: masks.append(geo['m_GInfo']['m_flags']))
    out = {'curves': [], 'fills': [], 'texts': []}
    for flags in (0x8c004, 0x880e4):
        node = {'m_GInfo': {'m_flags': flags}, 'm_pFaces': [{'m_pGFilling': {}}]}
        walker.node({'ptr': 1, 'obj': node}, np.eye(3), np.zeros(3), 1, out, 2, 3)
    for flags in (0x1088204, 0x10882e4):
        node = {'m_GInfo': {'m_flags': flags}, 'm_origin': [0, 0, 0],
                'm_dirVec': [1, 0, 0], 'm_endParams': [0, 1]}
        walker.node({'ptr': 2, 'obj': node}, np.eye(3), np.zeros(3), 1, out, 2, 3)
    assert masks == ([0x8c004] if enabled else [0x8c004, 0x880e4])
    assert [c['flags'] for c in out['curves']] == ([0x1088204] if enabled else [0x1088204, 0x10882e4])
