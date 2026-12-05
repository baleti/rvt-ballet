from rvtsheets.svg import tspans


def test_tabs_advance_to_default_half_inch_stops():
    out = tspans(["R\t- Roof\t\tRefer"], 0.0, 2.0, 3.0, measure=lambda t: len(t) * 1.5)
    assert out.count("<tspan x=") == 4                      # the line itself + three segments
    assert '<tspan x="12.700">- Roof</tspan>' in out          # first stop at 0.5 in = 12.7 mm
    assert '<tspan x="38.100">Refer</tspan>' in out           # "- Roof" ends at 12.7 + 9 = 21.7 mm -> stop 25.4, second tab -> 38.1


def test_no_measure_keeps_plain_tab():
    out = tspans(["a\tb"], 0.0, 2.0, 3.0)
    assert "a\tb" in out
