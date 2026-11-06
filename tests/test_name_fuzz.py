"""check_name / lock name / backup name never raise anything but SaveError for odd names (lone surrogates from Windows invalid UTF-16, controls, device names, long strings), on every platform rule. Seeded fuzz, synthetic."""
import os, sys, random
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from savegate.names import check_name
from savegate.errors import SaveError
from savegate import guard, backup

ALPHA = list('ab.. /\\:*?"<>|$~-') + ['é', '́', '¹', '\x00', '\x1f', '\ud800', '\udc80', '\udfff', '\U0001F600', 'CON', 'NUL', 'COM1', 'é' * 50]

def test_fuzz():
    r = random.Random(5); bad = []
    for _ in range(6000):
        n = ''.join(r.choice(ALPHA) for _ in range(r.randint(0, 12)))
        for plat in ('win32', 'darwin', 'linux'):
            try: check_name('/x/' + n, plat)
            except SaveError: pass
            except Exception as e: bad.append((plat, n, type(e).__name__))
        for f in (guard.lock_name_key, backup._bn, backup._key):
            try: f(n)
            except Exception as e: bad.append((f.__name__, n, type(e).__name__))
    assert not bad, bad[:5]
