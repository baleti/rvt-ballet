"""MEP-discipline shaded plans / sections: architectural / structural categories print paper white (rme_basic E101 / E301 / M601 Revit PDFs)"""
import numpy as np
from rvtsheets import shaded3d


class _D:
    doc = {'categories': {-2000011: {}, -2001040: {}, 77: {'parent': -2000011}}}


def _tris(n):
    return np.zeros((n, 3, 3))


def test_mep_section_arch_faces_paper(monkeypatch):
    monkeypatch.delenv('RVT_MEP_SHADE_PAPER', raising=False)
    C = np.array([[247, 235, 201], [190, 190, 190], [10, 20, 30]], float)
    K = np.array([-2000011, -2001040, 77])                 # wall, electrical equipment, wall subcategory
    out = shaded3d._mep_paper(_D(), {'discipline': 8, 'kind': 'section'}, C, K)
    assert (out[0] >= 255 / 0.26).all() and (out[2] >= 255 / 0.26).all()
    assert tuple(out[1]) == (190, 190, 190)
    # lit through render(): the wall prints white even on a face turned from the light
    png, w, h = shaded3d.render(np.array([[[0, 0, 0], [1, 0, 0], [0, 1, 0]]], float), out[:1], np.ones(1), np.array([0.3, 0.3, 10.0]),
                                np.array([1.0, 0, 0]), np.array([0, 1.0, 0]), np.array([0, 0, -1.0]), None, None, 8, False, ortho_half=(1, 1),
                                centre=(0, 0), sky=((255, 255, 255), (255, 255, 255)), sun=(1.0, 0.0, 0.05))
    import io
    from PIL import Image
    assert np.asarray(Image.open(io.BytesIO(png)).convert('RGB')).min() == 255


def test_architectural_view_and_switch_keep_colours(monkeypatch):
    C = np.array([[247, 235, 201]], float); K = np.array([-2000011])
    assert tuple(shaded3d._mep_paper(_D(), {'discipline': 1}, C, K)[0]) == (247, 235, 201)
    monkeypatch.setenv('RVT_MEP_SHADE_PAPER', '0')
    assert tuple(shaded3d._mep_paper(_D(), {'discipline': 8}, C, K)[0]) == (247, 235, 201)
