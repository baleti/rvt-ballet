"""A file whose layout the cold reader cannot walk (Revit 2017 samples: 0 segments for thousands of elements) must be REFUSED (exit 1, one-line message,
empty stdout), never answered with an empty list that reads as 'no sheets / no levels in the model'. Years the reader supports must keep answering.
PUBLIC Autodesk samples (skipped when the corpus is absent). RVT_Q_UNSUP_CHECK=0 restores the old behaviour. Run: python -m pytest tests/test_fastquery_unsupported_layout.py"""
import glob, os, subprocess, sys
import pytest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CORPUS = os.path.expanduser('~/rvt-research/corpus')


def run(cmd, path, **env):
    r = subprocess.run([sys.executable, '-m', 'rvtballet.fastquery', cmd, path, '--json'], cwd=ROOT, env=dict(os.environ, **env), capture_output=True, text=True, timeout=300)
    return r.returncode, r.stdout, r.stderr


def sample(year, pat):
    fs = sorted(glob.glob(os.path.join(CORPUS, year, pat)))
    if not fs: pytest.skip('public corpus missing')
    return fs[0]


@pytest.mark.parametrize('cmd', ('sheets', 'levels', 'walls', 'families', 'counts'))
def test_2017_refused_not_empty(cmd):
    rc, out, err = run(cmd, sample('2017', '02_Arch_Link_Model.rvt'))
    assert rc == 1, (rc, err[-300:])
    assert out == '' and 'Traceback' not in err
    assert 'not supported by the cold reader' in err and len(err.strip().splitlines()) == 1


def test_old_behaviour_switch():
    rc, out, err = run('levels', sample('2017', '02_Arch_Link_Model.rvt'), RVT_Q_UNSUP_CHECK='0')
    assert rc == 0 and out.strip() == '[]'


@pytest.mark.parametrize('year,pat', (('2022', '32_Arch_Link_Model.rvt'), ('2024', '*HVAC*.rvt'), ('2026', '55_Snowdon_Towers_Sample_Structural.rvt')))
def test_supported_years_still_answer(year, pat):
    rc, out, err = run('levels', sample(year, pat))
    assert rc == 0 and len(out.strip()) > 3, (rc, err[-300:])
