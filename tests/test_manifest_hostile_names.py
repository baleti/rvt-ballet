import json, os
from rvtx.cli import write_json


def test_hostile_names_round_trip_strict_json(tmp_path):
    names = ['a\nb', 'q"uote', 'c,omma', '=1+1', 'x' * 100000, '\r\nz', ' y', '\ud800', '\x00nul', '\U0001F600', '</script>', '\\']
    p = str(tmp_path / 'm.json')
    write_json(p, {'families': [{'name': n} for n in names], 'big': float('inf')})
    def bad(c): raise ValueError('non-finite constant ' + c)
    back = json.loads(open(p, 'rb').read().decode('utf-8'), parse_constant=bad)      # a strict reader must accept the file
    assert [f['name'] for f in back['families']] == names
