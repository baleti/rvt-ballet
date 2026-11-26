"""stroke_compare col_any: a Revit line counts as colour-equal when any of our direction-compatible strokes within tolerance has its colour
(overlapping / crossing lines of two colours made the nearest-neighbour colour test report false misses on Snowdon S000 / S600)"""
import os, sys
import pymupdf
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools'))
import stroke_compare as sc


def pdf(path, lines):
    d = pymupdf.open(); p = d.new_page(width=200, height=200)
    for (x0, y0, x1, y1), col in lines:
        p.draw_line((x0, y0), (x1, y1), color=col, width=0.5)
    d.save(path)


def test_overlap_of_two_colours(tmp_path):
    a, b = str(tmp_path / 'r.pdf'), str(tmp_path / 'o.pdf')
    orange, black = (1, 0.5, 0), (0, 0, 0)
    pdf(a, [((20, 100, 180, 100), orange), ((20, 150, 180, 150), black)])
    # ours: orange line plus a black line 0.3 pt off it (drawn later, nearest to Revit's samples), black line alone
    pdf(b, [((20, 100.3, 180, 100.3), orange), ((20, 100, 180, 100), black), ((20, 150, 180, 150), black)])
    r = sc.compare(a, b)
    assert r['matched'] > 0.99 and r['col_any'] > 0.99


def test_wrong_colour_still_counts(tmp_path):
    a, b = str(tmp_path / 'r.pdf'), str(tmp_path / 'o.pdf')
    pdf(a, [((20, 100, 180, 100), (1, 0.5, 0))])
    pdf(b, [((20, 100, 180, 100), (0, 0, 0))])
    r = sc.compare(a, b)
    assert r['matched'] > 0.99 and r['col_any'] < 0.01 and r['col_equal'] < 0.01


def test_width_any_at_overlap(tmp_path):
    a, b = str(tmp_path / "r.pdf"), str(tmp_path / "o.pdf")
    d = pymupdf.open(); p = d.new_page(width=200, height=200); p.draw_line((20, 100), (180, 100), width=1.8); d.save(a)
    d = pymupdf.open(); p = d.new_page(width=200, height=200); p.draw_line((20, 100.3), (180, 100.3), width=1.8); p.draw_line((20, 100), (180, 100), width=0.36); d.save(b)
    r = sc.compare(a, b)
    assert r["w_any"] > 0.99


def test_strokes_off_the_page_are_ignored(tmp_path):
    """Revit keeps off-sheet viewport content in its PDFs (2023 rst_advanced S164618): it must not count as missing"""
    a, b = str(tmp_path / "r.pdf"), str(tmp_path / "o.pdf")
    d = pymupdf.open(); p = d.new_page(width=200, height=200); p.draw_line((20, 100), (180, 100), width=0.5); p.draw_line((20, -300), (180, -300), width=0.5); d.save(a)
    d = pymupdf.open(); p = d.new_page(width=200, height=200); p.draw_line((20, 100), (180, 100), width=0.5); d.save(b)
    r = sc.compare(a, b)
    assert r["matched"] > 0.99 and r["revit_len"] < 200
