"""judge1 batch: when the control opens but the OUTPUT yields no Revit result (Revit crashed/hung on every fresh try, or a lane fault), the
case must still be REPORTED (CASE ... INFRA line + verdict-ledger row), not dropped silently (7 of 22 cases of one 2026-11-22 batch vanished
this way). Code stays INFRA (never a file verdict). Guest stubbed; no VM."""
import os, sys, types, contextlib, tempfile, json, io
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools'))
import rvt_judge1 as J

CTL = 'RESULT ok\nCOMPARE only_original=0 only_resaved=0\nBBOXNULL 0\nEH 1 0000abcd\nEH 2 0000beef\n'

def main():
    td = tempfile.mkdtemp()
    g = types.ModuleType('guest'); g.RD = td + '/lane9/'
    @contextlib.contextmanager
    def vmlock(): yield None
    g.vmlock = vmlock; g.down = lambda y: None; sys.modules['guest'] = g
    J.CACHE = td + '/cache'; J._arm_watchdog = lambda *a, **k: None
    os.environ['RVT_JUDGE1_NOISE'] = '0'; os.environ['RVT_JUDGE1_LEDGER'] = td + '/ledger.jsonl'; os.environ.pop('RVT_JUDGE1_SCREEN', None)
    J.guest_run = lambda guest, year, f, loc, par, tag, wd, **k: CTL if tag.startswith('j1c') else None
    orig = os.path.join(td, 'o.rvt'); out = os.path.join(td, 'x.rvt'); open(orig, 'wb').write(b'orig'); open(out, 'wb').write(b'out')
    case = {'year': 2024, 'orig': orig, 'out': out, 'exp': [], 'allowed': {5}, 'name': 'nooutput_case'}
    buf = io.StringIO(); old = sys.stdout; sys.stdout = buf
    try: r = J.judge_batch([case], td + '/wd')
    finally: sys.stdout = old
    text = buf.getvalue()
    assert [x[1] for x in r] == [3], r
    assert 'CASE nooutput_case INFRA' in text, text
    rows = [json.loads(l) for l in open(td + '/ledger.jsonl')]
    assert rows and rows[-1]['name'] == 'nooutput_case' and rows[-1]['verdict'] == 'INFRA', rows
    print('ok')

if __name__ == '__main__':
    main()
