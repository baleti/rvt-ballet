"""Static guard for the guest poller: row building must not use the -f operator on
user-controlled strings (a FormatError in the guest left every timeline CSV header-only)."""
import os, re

PS1 = os.path.join(os.path.dirname(__file__), '..', 'tools', 'rvt_save_timeline.ps1')


def test_rows_built_by_concatenation():
    src = open(PS1, encoding='utf-8').read()
    for ln in src.splitlines():
        if '$rows.Add(' in ln and 'foreach ($k in' in ln:
            assert ' -f ' not in ln, ln
