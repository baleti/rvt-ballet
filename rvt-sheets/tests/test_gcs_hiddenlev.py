from rvtsheets import gcsched
from test_gcsched import _prims


class _F:
    def __init__(self, hidden): self.hidden = hidden
    def eid(self, x): return x
    def rec(self, i):
        if i == 1: return {'fields': {'m_visGridIntPntArr': [{'m_grid0Id': 10, 'm_grid1Id': 11, 'm_offset0': 0.0, 'm_offset1': 0.0, 'm_columnIdArr': [5]}],
                                      'm_columnsPerRow': 2, 'm_hiddenLevelIds': self.hidden}}
        return {'fields': {'m_text': {10: '2', 11: 'A'}[i]}}


def _texts(out): return {p['text'] for p in out if p['t'] == 'text'}


def test_hidden_level_gets_no_row(monkeypatch):
    monkeypatch.setenv('RVT_GCS_HIDDENLEV', '1')
    assert {'L1', 'L2'} <= _texts(gcsched.rebuild({}, _F([]), {'id': 1, 'scale': 100}, _prims()))
    out = gcsched.rebuild({}, _F([2]), {'id': 1, 'scale': 100}, _prims())
    t = _texts(out)
    assert 'L1' in t and 'L2' not in t and '10' not in t
    fr = [p['pts'] for p in out if p['t'] == 'line' and p.get('part') == 'frame']
    assert max(q[1] for ps in fr for q in ps) > 10                                 # the hidden level still sets the top of the frame
    assert not any(abs(ps[0][1] - 10) < 1e-6 and abs(ps[1][1] - 10) < 1e-6 for ps in fr)   # but draws no level line
    assert any(abs(ps[0][1]) < 1e-6 and abs(ps[1][1]) < 1e-6 for ps in fr)          # the shown level keeps its line


def test_switch_off_keeps_hidden_level(monkeypatch):
    monkeypatch.setenv('RVT_GCS_HIDDENLEV', '0')
    assert 'L2' in _texts(gcsched.rebuild({}, _F([2]), {'id': 1, 'scale': 100}, _prims()))


class _FT(_F):
    def rec(self, i):
        r = super().rec(i)
        if i == 1: r['fields'].update({'m_titleHeight': 1.5, 'm_title': 'Sched'})
        return r


def test_title_row_over_each_segment(monkeypatch):
    monkeypatch.setenv('RVT_GCS_TITLE', '1')
    a = gcsched.rebuild({}, _F([]), {'id': 1, 'scale': 100}, _prims())
    b = gcsched.rebuild({}, _FT([]), {'id': 1, 'scale': 100}, _prims())
    top = lambda o: max(q[1] for p in o if p['t'] == 'line' for q in p['pts'])
    assert abs(top(b) - top(a) - 1.5) < 1e-6                                       # the frame grows by the title row
    t = [p for p in b if p['t'] == 'text' and p['text'] == 'Sched']
    assert len(t) == 1 and t[0]['halign'] == 1 and top(a) < t[0]['origin'][1] < top(b) + 0.1      # hangs from just over the row's top line


class _FB(_F):
    def rec(self, i):
        r = super().rec(i)
        if i == 1: r['fields']['m_aoAttrs'] = [{'obj': {}}, {'obj': {'m_bBold': 1}}]
        return r


def test_level_texts_twice_zero_elevation_once(monkeypatch):
    # Revit 2022 / 2023 PDF of rst_advanced S-2.2 (bold level attribute): '03 - Floor', '7600' ... twice at one spot, the elevation '0' once;
    # rst_basic S205 (plain level attribute): once
    monkeypatch.setenv('RVT_GCS_DOUBLE', '1')
    plain = [p for p in gcsched.rebuild({}, _F([]), {'id': 1, 'scale': 100}, _prims()) if p['t'] == 'text' and p.get('gcs_page') == 0]
    assert sum(p['text'] == 'L2' for p in plain) == 2
    out = [p for p in gcsched.rebuild({}, _FB([]), {'id': 1, 'scale': 100}, _prims()) if p['t'] == 'text' and p.get('gcs_page') == 0]
    n = lambda s: sum(p['text'] == s for p in out)
    assert (n('L1'), n('L2'), n('10'), n('0')) == (4, 4, 4, 2)          # two strips each
    monkeypatch.setenv('RVT_GCS_DOUBLE', '0')
    out = [p for p in gcsched.rebuild({}, _FB([]), {'id': 1, 'scale': 100}, _prims()) if p['t'] == 'text' and p.get('gcs_page') == 0]
    assert sum(p['text'] == 'L2' for p in out) == 2


def test_level_text_baselines_by_font():
    assert gcsched.level_text_baselines('Arial') == (6.45, 13.05, 13.1)
    assert gcsched.level_text_baselines('Arial Black') == (10.0, 17.6, 15.9)
    v = gcsched.level_text_baselines('Verdana')                 # between the two by its win height
    assert 6.45 < v[0] < 10.0 and gcsched.level_text_baselines(None) == (6.45, 13.05, 13.1)
