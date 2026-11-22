"""judge1 builds its guest C# script by pasting the twin edit list and the readback parameter items into regular string literals.
Regression (c5x-opusyears 2026-11-22): a hostile expected string (quotes, CRLF, tab, BOM, CJK) broke the script compile ('; expected'),
so the Revit-made twin was never produced and a differing id could not be explained (2021 Construction hostile set_string FAIL).
No VM needed: a fake guest captures the script."""
import os, re, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools'))
import rvt_judge1 as J

HOSTILE = '﻿中文 üß é ‍ "q" \'a\' <&> tab\tline\r\nend \\ x \U0001F600'
LIT = r'"((?:[^"\\\r\n]|\\.)*)"'      # one C# regular string literal, nothing raw that would end it


class _Stop(Exception): pass


class _Guest:
    cs = None
    def fresh(self, year): return 1
    def put(self, *a): pass
    def gssh(self, *a): return ''
    def run_job(self, year, port, cs, tag, timeout):
        _Guest.cs = cs; raise _Stop()


def _cs_decode(body):
    units = []      # C# escapes are UTF-16 code units; rebuild the Python string from them
    i = 0
    while i < len(body):
        if body[i] == '\\':
            n = body[i + 1]
            if n == 'u': units.append(int(body[i + 2:i + 6], 16)); i += 6; continue
            units.append(ord({'\\': '\\', '"': '"', 'n': '\n', 'r': '\r', 't': '\t', '0': '\0'}[n])); i += 2; continue
        units.append(ord(body[i])); i += 1
    return b''.join(u.to_bytes(2, 'little') for u in units).decode('utf-16-le')


def _literal(cs, decl):
    line = next(l for l in cs.split('\n') if l.lstrip().startswith(decl))
    m = re.match(r'\s*' + re.escape(decl) + r'\s*' + LIT + r'(\.Split\(.*\))?;', line)
    assert m, 'C# literal broken by the substituted text: %r' % line[:160]
    return _cs_decode(m.group(1))


def _render(twin, par):
    _Guest.cs = None
    try: J.guest_run(_Guest(), 2021, '/nonexistent/x.rte', [], par, 'j1tTEST', '/tmp', tries=1, twin=twin)
    except _Stop: pass
    return _Guest.cs


def test_hostile_twin_value_survives_into_script():
    twin = J.twin_string([{'kind': 'param', 'eid': 281147, 'name': 'Comments', 'type': 'String', 'value': HOSTILE}])
    assert twin, 'hostile value must still get a twin (no | and no record separator in it)'
    cs = _render(twin, ['281147|Comments'])
    assert cs is not None
    assert _literal(cs, 'string twin =') == twin
    assert _literal(cs, 'string[] parItems =') == '281147|Comments'


def test_param_name_with_quote_survives():
    cs = _render('', ['5|Say "hi"', '6|back\\slash'])
    assert _literal(cs, 'string[] parItems =') == J.RS.join(['5|Say "hi"', '6|back\\slash'])


def test_plain_ascii_unchanged():
    # cached controls are keyed by the script hash: plain values must render exactly as before the escaping
    assert J._cs_lit('param|493612|Comments|inplace-safety' + J.RS + 'move|1|0.5|0.0|0.0') == 'param|493612|Comments|inplace-safety' + J.RS + 'move|1|0.5|0.0|0.0'
    assert J._cs_lit('abc 123 <&> \'x\'') == 'abc 123 <&> \'x\''


if __name__ == '__main__':
    for k, v in list(globals().items()):
        if k.startswith('test_'): v(); print('PASS', k)
