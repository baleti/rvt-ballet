"""wrapped rich text keeps its bold / italic runs when the wrap is not the regular-face wrap (synthetic text)"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from rvtsheets.svg import _walk_runs


def test_italic_wrap_keeps_runs():
    paras = ['Project Management & Architectural Modeling:', '', 'Cartesian Inverse, PA']
    runs = [[(paras[0], False, True)], [], [('Cartesian ', True, False), ('Inverse, PA', True, False)]]
    lines = ['Project Management & ', 'Architectural Modeling:', '', 'Cartesian Inverse, PA']
    nr = _walk_runs(paras, runs, lines)
    assert nr is not None and len(nr) == 4
    assert all(i for _, b, i in nr[0]) and all(i for _, b, i in nr[1])
    assert nr[2] == [] and all(b for _, b, i in nr[3])
    assert [''.join(t for t, _, _ in r) for r in nr] == lines


def test_mismatch_gives_none():
    assert _walk_runs(['abc def'], [[('abc def', True, False)]], ['abc', 'xyz']) is None
    assert _walk_runs(['abc def'], [[('abc def', True, False)]], ['abc']) is None
