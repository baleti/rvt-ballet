from rvtsheets.viewdraw import _carry_runs


def test_bold_run_follows_wrapped_lines():
    st = [[("R\t- Roof\t\tRefer to drg.", False, False), ("4000s", True, False)], [("EW", False, False)]]
    plain = "\n".join("".join(t for t, _, _ in l) for l in st)
    out = _carry_runs(plain, st, "R\t- Roof\t\tRefer to\ndrg.4000s\nEW")
    assert out[1] == [("drg.", False, False), ("4000s", True, False)]
    assert out[0] == [("R\t- Roof\t\tRefer to", False, False)]


def test_no_bold_returns_none_and_mismatch_bails():
    st = [[("abc", False, False)]]
    assert _carry_runs("abc", st, "abc") is None
    assert _carry_runs("abc", [[("abc", True, False)]], "xyz") is None
