import os, sys, re, pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'tools'))
import rtftext as R

RTF = b'{\\rtf1\\ansi\\ansicpg1252\\deff0{\\fonttbl{\\f0\\fnil\\fcharset0 Arial;}}\r\n\\pard\\cf1\\fs19 Chase for Electrical Conduits\\par\r\n}\r\n\x00'
CTL = lambda x: re.findall(rb'\\[a-z]+-?\d*', x)


def test_same_length_keeps_everything_else():
    out = R.replace_run(RTF, 'Conduits', 'Pipework')
    assert len(out) == len(RTF) and out.endswith(b'\x00') and CTL(out) == CTL(RTF)
    assert b'Chase for Electrical Pipework' in out


def test_length_prefix_follows_resize():
    out = R.replace_run(RTF, 'Chase for Electrical Conduits', 'Chase')
    arr = R.pack_array(out)
    assert R.unpack_array(arr) == out and len(arr) == len(RTF) - 24 + 4


def test_escaping_specials_and_non_ascii():
    out = R.replace_run(RTF, 'Chase for Electrical Conduits', 'Gaine \u00e9lectrique \u2013 \u7ba1 {x}\\y')
    assert b"Gaine \\'e9lectrique \\'96 \\u31649? \\{x\\}\\\\y" in out
    assert CTL(RTF) != [] and out.endswith(b'\\par\r\n}\r\n\x00')


def test_ambiguous_or_missing_old_text_refused():
    with pytest.raises(R.RtfTextError): R.replace_run(RTF, 'nope', 'x')
    with pytest.raises(R.RtfTextError): R.replace_run(RTF, 'e', 'x')      # many matches


def test_line_breaks_refused_and_bad_prefix_detected():
    with pytest.raises(R.RtfTextError): R.encode_text('a\nb')
    with pytest.raises(R.RtfTextError): R.unpack_array(b'\x05\x00\x00\x00ab')
