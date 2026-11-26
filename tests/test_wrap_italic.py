"""Italic paragraphs wrap with the italic face: Snowdon consultant block heading (19 pt Trebuchet MS italic, 110.2 mm box).
Revit 2024 PDF breaks before Architectural; the regular face (109.7 mm) would keep it on line 1, the italic face (111.2 mm) does not."""
import shutil, subprocess
import pytest
from rvtsheets.viewdraw import wrap_text

T = "Project Management & Architectural Modeling:"


def _has(face):
    if not shutil.which("fc-match"): return False
    return "trebuc" in subprocess.run(["fc-match", "-f", "%{file}", "Trebuchet MS:" + face], capture_output=True, text=True).stdout.lower()


@pytest.mark.skipif(not (_has("italic") and _has("regular")), reason="Trebuchet MS not installed")
def test_italic_face_wraps_like_revit():
    em = 19 * 25.4 / 72
    assert wrap_text(T, 110.2, em, "Trebuchet MS", italic=True).split("\n")[0] == "Project Management &"
    assert wrap_text(T, 110.2, em, "Trebuchet MS").split("\n")[0] == "Project Management & Architectural"
