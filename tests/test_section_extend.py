"""plan section lines span the section view's crop width (m_boundedSpace), extended when the stored front cut is shorter (Revit 2024 PDF
Snowdon Plumbing P100: front cut 11.9 ft, crop 76 ft, Revit draws the long line) and clipped when it is longer (Commercial, existing rule)"""
import os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets.annot import _section_visible

BS = {'m_orig': [-73.4, -3.88, 28.0], 'm_basis': [[0.0, 1.0, 0.0], [0.0, 0.0, 1.0], [-1.0, 0.0, 0.0]],
      'm_boundOffset': [[49.14, -26.98], [-17.6, -48.2], [8.0, 0.0]], 'm_boundActive': [[1, 1], [1, 1], [1, 0]]}
V = {'kind': 'plan', 'crop': {}}


def test_short_front_cut_extends_to_crop_width():
    P = np.array([[-73.4, 19.04], [-73.4, 7.19]])
    Q = _section_visible(P, BS, np.zeros(3), np.eye(3), V, 96)
    assert np.allclose(Q, [[-73.4, 45.26], [-73.4, -30.86]], atol=1e-6)        # head end (first point) at the far bound, tail at the near one


def test_extension_switch_and_inactive_crop():
    P = np.array([[-73.4, 19.04], [-73.4, 7.19]])
    os.environ['RVT_SECTION_EXTEND'] = '0'
    try: assert np.allclose(_section_visible(P, BS, np.zeros(3), np.eye(3), V, 96), P)
    finally: os.environ.pop('RVT_SECTION_EXTEND')
    bs = dict(BS, m_boundActive=[[0, 0], [0, 0], [1, 0]])
    # crop width not active: Revit 2024 still spans the stored width (Snowdon P103 'Sanitary Riser Rear Wall'); the old rule behind a switch
    assert np.allclose(_section_visible(P, bs, np.zeros(3), np.eye(3), V, 96), [[-73.4, 45.26], [-73.4, -30.86]], atol=1e-6)
    os.environ['RVT_SECTION_EXTEND_INACTIVE'] = '0'
    try: assert np.allclose(_section_visible(P, bs, np.zeros(3), np.eye(3), V, 96), P)
    finally: os.environ.pop('RVT_SECTION_EXTEND_INACTIVE')


def test_long_front_cut_still_clipped():
    P = np.array([[-73.4, 60.0], [-73.4, -40.0]])
    Q = _section_visible(P, BS, np.zeros(3), np.eye(3), V, 96)
    assert np.allclose(Q, [[-73.4, 45.26], [-73.4, -30.86]], atol=1e-6)


def test_section_line_category(monkeypatch):
    # Revit 2024 PDF of Snowdon Plumbing P100: section lines 0.58 pt = pen 3 = category -2000201's style (-2000200 is pen 1)
    from rvtsheets.annot import section_line_cat
    monkeypatch.setenv('RVT_SECLINE_CAT', '1')
    assert section_line_cat({'categories': {-2000200: {}, -2000201: {}}}) == -2000201
    assert section_line_cat({'categories': {-2000200: {}}}) == -2000200
    monkeypatch.setenv('RVT_SECLINE_CAT', '0')
    assert section_line_cat({'categories': {-2000201: {}}}) == -2000200


def _p106_view():
    # Snowdon Plumbing view R2 (sheet P106, 1:96): crop -128.61 .. 94.78 x -32.21 .. 49.72 ft, annotation offsets 1" each side (inactive)
    return {'kind': 'plan', 'origin': [0.0, 0.0, 0.0], 'right': [1.0, 0.0, 0.0], 'up': [0.0, 1.0, 0.0],
            'crop': {'crop_active': 1, 'origin': [0.0, 0.0, 0.0], 'basis': [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0]],
                     'bounds': [[-128.61, 94.78], [-32.21, 49.72]], 'annotation_crop_active': 0, 'annotation_offsets': [1 / 12] * 4}}


def test_extended_line_cut_at_annotation_crop(monkeypatch):
    # P106 section 'Sanitary riser' (front cut -15.67 .. 163.21 at y -11.71, crop width -37.39 .. 154.6): Revit's line ends at x 102.8 =
    # crop right + 8 ft (offset 1" x 96), not 1.9 ft inside the crop (92.88, 31.5 mm of paper short)
    bs = {'m_orig': [62.17, 0.0, 0.0], 'm_basis': [[1.0, 0.0, 0.0], [0.0, 0.0, 1.0], [0.0, 1.0, 0.0]],
          'm_boundOffset': [[92.4317, -99.5553], [50.8, -46.0], [2.0, 0.0]], 'm_boundActive': [[1, 1], [1, 1], [1, 0]]}
    P = np.array([[-15.67, -11.71], [163.21, -11.71]])
    Q = _section_visible(P, bs, np.zeros(3), np.eye(3), _p106_view(), 96)
    assert np.allclose(Q, [[-37.3853, -11.71], [102.78, -11.71]], atol=1e-3)
    monkeypatch.setenv('RVT_SECTION_ANNOCLIP', '0')
    Q = _section_visible(P, bs, np.zeros(3), np.eye(3), _p106_view(), 96)
    assert np.allclose(Q[1], [94.78 - 1.9, -11.71], atol=1e-3)
