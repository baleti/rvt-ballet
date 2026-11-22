"""cold collect --fields (Mark, Comments, Type Mark) equals the editor/reader parameter readback for every row, on the public Autodesk 2024 Snowdon Structural
sample (skipped when the corpus is absent). Same bug class as the SLIM keep fix for instance Mark. Run: python -m pytest tests/test_collect_params_vs_readback.py"""
import os, sys
import pytest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = os.path.expanduser('~/rvt-research/corpus/2024/43_Snowdon_Towers_Sample_Structural.rvt')
CASES = (('FamilyInstance', ['Mark', 'Comments'], 6), ('FamilySymbol', ['Type Mark'], 19))


@pytest.mark.skipif(not os.path.exists(P), reason='corpus absent')
def test_collect_fields_equal_readback():
    sys.path[:0] = [ROOT, os.path.expanduser('~/rvt-research')]
    from rvtballet import fastquery as Q
    import rvt_params
    R = rvt_params.params(P); seen = 0
    for cls, flds, _ in CASES:
        rows = Q.collect(P, cls=cls, fields=flds, workers=2, log=lambda *a: None)
        for fl in flds:
            for r in rows:
                want = (R.get(r['id']) or {}).get('params', {}).get(fl); got = r.get(fl)
                if want in (None, '') and got in (None, ''): continue
                seen += 1
                assert want == got, (cls, fl, r['id'], want, got)
    assert seen >= 25, seen          # 6 Comments + 19 Type Mark non-blank in this sample
