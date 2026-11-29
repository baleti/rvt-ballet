import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from rvtsheets import gfx, viewdraw as V

RTF = (b'{\\rtf1\\ansi\\deff0{\\fonttbl{\\f0\\fnil Trebuchet MS;}}\\pard\\f0\\fs19 a \\b Bold run\\b0  end.\\par\r\n'
       b' \\par\r\nlast line ends with a space. \\par\r\n}')

def test_trailing_space_paragraph_keeps_bold():
    os.environ['RVT_RUNS_RSTRIP'] = '1'
    r = V._carry_runs(gfx.rtf_text(RTF), gfx.rtf_styled(RTF), gfx.rtf_text(RTF))
    assert r is not None and ('Bold run', True, False) in [x for ln in r for x in ln]

def test_without_rule_runs_are_lost():
    os.environ['RVT_RUNS_RSTRIP'] = '0'
    try: assert V._carry_runs(gfx.rtf_text(RTF), gfx.rtf_styled(RTF), gfx.rtf_text(RTF)) is None
    finally: os.environ['RVT_RUNS_RSTRIP'] = '1'
