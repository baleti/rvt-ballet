"""The command-line edit of a Revit 2020-2023 file is refused (the CLI passes finished bytes, which the pre-2024 gate never approves); the output must say why in plain words and write nothing.
Needs the Autodesk 2021 rst_basic sample (env RVT2021, default ~/rvtfix/corpus/2021/24_rst_basic_sample_project.rvt); skipped when absent. Fails without the note in editcli."""
import os, sys, subprocess, tempfile
F = os.environ.get('RVT2021', os.path.expanduser('~/rvtfix/corpus/2021/24_rst_basic_sample_project.rvt'))
if not os.path.exists(F): print('skip'); sys.exit(0)
with tempfile.TemporaryDirectory() as t:
    o = os.path.join(t, 'o.rvt')
    p = subprocess.run([sys.executable, '-m', 'rvtballet', 'edit', F, '-o', o, '--set-string', '1116436', 'Comments', 'x'], capture_output=True, text=True, timeout=280, cwd=os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
    out = p.stdout + p.stderr
    assert p.returncode != 0 and not os.path.exists(o) and 'Traceback' not in out, out[-300:]
    assert 'command-line edit hands the finished file' in out, out[-400:]
print('ok')
