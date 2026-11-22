import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'tools'))
import rvt_batch_judge as b

def test_rows_and_verdicts():
    t = ('ROW\ta\tok\t12\tFAILURE Warning x; DIALOG Dialog_Revit_DocWarnDialog; \n'
         'ROW\tb\tfail\t700\tCorruptModelException: ... (CArchiveException 105)\n'
         'ROW\tc\tok\t10\tDIALOG Dialog_Revit_RepairX; \n'
         'ROW\td\tok\t10\tFAILURE Error boom; \nBATCHDONE 4\n')
    r = b.parse_rows(t)
    assert set(r) == {'a', 'b', 'c', 'd'}
    v = {k: b.row_verdict(x[0], x[2])[0] for k, x in r.items()}
    assert v == {'a': 'PASS', 'b': 'FAIL', 'c': 'FAIL', 'd': 'FAIL'}

def test_flake_is_reopened_once(tmp_path, monkeypatch):
    import types, json, contextlib
    f = tmp_path / 'a.rvt'; f.write_bytes(b'x'); g = tmp_path / 'c.rvt'; g.write_bytes(b'y')
    man = tmp_path / 'm.tsv'; man.write_text('2026\t%s\tflaky\n2026\t%s\tbad\n' % (f, g))
    fake = types.SimpleNamespace(RD='/x/lane9/', vmlock=contextlib.nullcontext)
    monkeypatch.setitem(sys.modules, 'guest', fake)
    calls = []
    def rc(guest, year, ch, wd, ci):
        calls.append([n for n, _, _ in ch])
        out = {}
        for n, _, _ in ch:
            if n == 'bad': out[n] = ('FAIL', 'rejected/dialog: CorruptModelException (CArchiveException 105) DIALOG TaskDialog_Serious_Error_Occurred;', 5, 1)
            elif len(calls) == 1: out[n] = ('FAIL', 'rejected/dialog: DIALOG TaskDialog_Serious_Error_Occurred; OperationCanceledException', 5, 1)
            else: out[n] = ('PASS', 'opens (audit open + close; no readback)', 5, 1)
        return out
    monkeypatch.setattr(b, 'run_chunk', rc); led = tmp_path / 'l.jsonl'; monkeypatch.setattr(b, 'LEDGER', str(led))
    monkeypatch.setenv('HOME', str(tmp_path))
    b.main([str(man)])
    assert calls == [['flaky', 'bad'], ['flaky']]      # only the flake is re-opened; a CorruptModel stays conclusive
    rows = {r['name']: r for r in map(json.loads, led.read_text().splitlines())}
    assert rows['flaky']['verdict'] == 'PASS' and 're-open' in rows['flaky']['why'] and rows['bad']['verdict'] == 'FAIL'

def test_wrong_extension_is_infra():
    v, why = b.row_verdict('fail', "FileAccessException: File f0.rvt is not a valid .rvt file. Try changing the file's extension to .rte and opening it again.")
    assert v == 'INFRA' and 'not a file verdict' in why
