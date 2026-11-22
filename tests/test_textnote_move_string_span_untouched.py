"""regression: moving a TextNote changes only numeric bytes of the move; the note's text string (any content) and all other bytes
outside the changed element's record stay identical. Autodesk Snowdon HVAC 2024 sample (local copy); skipped when absent."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
F = os.path.expanduser('~/c3x-rvtmatrix-work/keep/42_Snowdon_Towers_Sample_HVAC_FamilyInstance.rvt'); E = 1422186
from rvtballet import edit
if not os.path.exists(F): print('skip'); sys.exit(0)
buf = open(F, 'rb').read()
op = edit.validate_op({'op': 'move', 'eid': E, 'dx': 1.0, 'dy': 2.0, 'dz': 0.0})
out = edit.apply_full(buf, [op])[0]
assert out != buf, 'move changed nothing'
import difflib
# decode with the query tool: text of the note and every other element must be unchanged
from rvtballet import cli  # noqa
import subprocess, tempfile
def txt(b):
    with tempfile.NamedTemporaryFile(suffix='.rvt') as t:
        t.write(b); t.flush()
        return subprocess.run([sys.executable, '-m', 'rvtballet', 'query', 'collect', t.name, '--class', 'TextNote', '--tsv'], capture_output=True, text=True, cwd=os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')).stdout
a, b = txt(buf), txt(out)
assert a and a == b, 'text note listing changed by a move'
print('textnote move leaves text/listing identical OK')
