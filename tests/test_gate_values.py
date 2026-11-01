"""114: only the literal string 'open' opens the gate; typos, booleans, numbers, nested junk, wrong format keys stay CLOSED."""
import os, sys, json, pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import savegate as sg
from savegate.core import gate_open


@pytest.mark.parametrize('doc,want', [
    ({'dwg': {'*': 'open'}}, True), ({'dwg': {'AC1032': 'open'}}, True), ({'dwg': {'AC1015': 'open'}}, False),
    ({'dwg': {'*': 'Open'}}, False), ({'dwg': {'*': 'OPEN'}}, False), ({'dwg': {'*': True}}, False), ({'dwg': {'*': 'true'}}, False),
    ({'dwg': {'*': 1}}, False), ({'dwg': {'*': ' open'}}, False), ({'dwg': 'open'}, False), ({'dwg': ['open']}, False),
    ({'rvt': {'*': 'open'}}, False), ({'DWG': {'*': 'open'}}, False), ([], False), ('open', False), (None, False), ({}, False)])
def test_values(tmp_path, doc, want):
    g = tmp_path / 'g.json'; g.write_text(json.dumps(doc))
    try: got = gate_open('dwg', 'AC1032', sg.Config(gate_file=str(g)))
    except Exception as e: got = 'EXC %s' % type(e).__name__
    assert got is want, (doc, got)
