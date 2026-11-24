import os, sys, importlib.util
_p = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools', 'sheet_oracle_table.py')
_s = importlib.util.spec_from_file_location('sheet_oracle_table', _p); T = importlib.util.module_from_spec(_s); _s.loader.exec_module(T)


def test_table_keeps_notes_section(tmp_path):
    md = tmp_path / 'n.md'; md.write_text('old table\n\n<!-- notes -->\n## Rules\n1. keep me\n')
    (tmp_path / 'cmp').mkdir()
    T.main([str(tmp_path / 'cmp'), '--md', str(md), '--label', 'x'])
    s = md.read_text()
    assert 'old table' not in s and 'ALL:' in s and s.endswith('<!-- notes -->\n## Rules\n1. keep me\n')
