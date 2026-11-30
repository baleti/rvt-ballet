"""(c1x-opussheetwords, RVT_PRETAG_MIRROR_YEAR) nested annotation text of a face hosted symbol whose plan frame is mirrored: Revit 2023+ keeps the
mirrored position and reads the text left to right about its box centre (2023 rme_basic E201 / E301 'OS': centres 9.03 pt from the 2022
position = twice the 4.51 pt box centre offset), Revit 2022 un-mirrors the frame (RVT_PRETAG_NOMIRROR)"""
import numpy as np
from rvtsheets import scene

D = [0.0, 0.0, 1.0]                                   # plan view dir (+z towards the viewer)
# face hosted on a wall: family x = -X, family z (face normal) = +Y; projected frame x = -X, y = +Y reads mirrored from +z
R = np.array([[-1.0, 0.0, 0.0], [0.0, 0.0, 1.0], [0.0, 1.0, 0.0]])


def test_frame_mirror_kept_for_2023():
    Rk = scene.annotation_frame(R, D, nomirror=False)
    assert np.allclose(Rk[:, 0], [-1, 0, 0]) and np.allclose(Rk[:, 1], [0, 1, 0])
    Ru = scene.annotation_frame(R, D)                 # 2022 behaviour
    assert np.allclose(Ru[:, 0], [1, 0, 0])


def test_readable_text_keeps_box_centre():
    w, h = 0.016273, 0.012598                         # 'OS' layout box 496 x 384 himetric, paper ft
    s = 96.0
    p = dict(t='text', text='OS', origin=[1.0, 2.0, 0.0], x=[-s, 0, 0], y=[0, s, 0], box=(w, h))
    q = scene.readable_text(p, D)
    assert np.allclose(q['x'], [s, 0, 0]) and np.allclose(q['y'], [0, s, 0])
    c0 = np.add(p['origin'], np.multiply(p['x'], w / 2)); c1 = np.add(q['origin'], np.multiply(q['x'], w / 2))
    assert np.allclose(c0, c1)
    assert scene.readable_text(q, D) is q             # already readable: unchanged
