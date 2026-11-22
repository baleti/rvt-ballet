"""collect --fields Mark on instances (c7x-rvtqmap / c2x-rvtquery): the SLIM keep filter dropped the parameter sets, so an instance Mark printed blank.
Public Autodesk 2025 Snowdon HVAC sample (skipped when absent): Air Terminals 1377544/1379181/1380293 carry Mark '1','3','4' (same as the editor readback);
the default (slim) output must equal RVT_Q_SLIM=0. Fails without the _PARAM_KEEP fix. Run: python -m pytest tests/test_collect_instance_mark.py"""
import os, subprocess, sys, json
import pytest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = os.path.expanduser('~/rvt-research/corpus/2025/48_Snowdon_Towers_Sample_HVAC.rvt')


def rows(**env):
    r = subprocess.run([sys.executable, '-m', 'rvtballet.fastquery', 'collect', P, '--category', 'Air Terminals', '--fields', 'id,Mark', '--json'],
                       cwd=ROOT, env=dict(os.environ, **env), capture_output=True, text=True, timeout=600)
    assert r.returncode == 0, r.stderr
    return {x['id']: x['Mark'] for x in json.loads(r.stdout)}


@pytest.mark.skipif(not os.path.exists(P), reason='corpus absent')
def test_instance_mark_slim_equals_full():
    a = rows()
    assert (a[1377544], a[1379181], a[1380293]) == ('1', '3', '4')
    assert a == rows(RVT_Q_SLIM='0')
