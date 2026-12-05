"""Revit PDF line widths: a sheet-level 0.1 mm pen prints 0.1 mm (0.283 pt), not the 0.13 mm hairline fitted to the old 150 dpi PNG export;
the only floor is 1/300 in (0.0847 mm). Evidence: tools/stroke_compare.py on 2022 rst_basic, width-equal stroke length 43-87 -> 87-99.6 percent on 8 sheets."""
import importlib, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _svg(env):
    old = {k: os.environ.get(k) for k in env}
    os.environ.update(env)
    try:
        from rvtsheets import style, svg
        importlib.reload(style); importlib.reload(svg)
        s = svg.SVG((0, 0, 1, 1)); out = {}
        for w in (0.05, 0.0762, 0.1, 0.18):
            s.parts = []; s.prim({'t': 'line', 'pts': [(0, 0), (1, 1)]}, {'w': w, 'rgb': [0, 0, 0], 'dash': None})
            out[w] = float(re.search(r'stroke-width="([0-9.]+)"', s.parts[0]).group(1))
        return out
    finally:
        for k, v in old.items():
            if v is None: os.environ.pop(k, None)
            else: os.environ[k] = v
        from rvtsheets import style, svg
        importlib.reload(style); importlib.reload(svg)


def test_pen_width_printed_exactly_above_floor():
    w = _svg({})
    assert w[0.1] == 0.1 and w[0.18] == 0.18
    assert abs(w[0.0762] - 25.4 / 300) < 1e-3 and abs(w[0.05] - 25.4 / 300) < 1e-3     # below the floor: 1/300 in


def test_old_hairline_switch():
    assert _svg({'RVT_SHEET_MIN_W': '0.13'})[0.1] == 0.13
