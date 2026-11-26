"""Field footprint of product edits (c6x-rvtwrite 148-150): on the LOCAL synthetic 2026 scene (env S26, default ~/c6x-tmp/s26.rte; skipped when absent) each op changes exactly the fields it declares and nothing else.
move 303699 +1 ft x -> only .m_instOrigin[0] (2.0 -> 3.0); rotate 303700 90 -> only .m_RefDir[0] and [1]; set_string 303696 Mark -> only the one string value. Fails if a writer change touches any other field of the element."""
import os, sys, json, subprocess, tempfile
S = os.environ.get('S26', os.path.expanduser('~/c6x-tmp/s26.rte'))
if not os.path.exists(S): print('skip'); sys.exit(0)
root = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
def run(*a):
    return subprocess.run([sys.executable, '-m', 'rvtballet', *a], capture_output=True, text=True, cwd=root, timeout=280)
def changed(out, eid):
    p = run('diff', S, out, '--all-records', '--deep', str(eid), '--json'); txt = p.stdout
    d = json.JSONDecoder().raw_decode(txt[txt.index('{'):])[0]
    diff = d['all_records']['differing']
    assert set(diff) == {str(eid)}, ('other records differ', sorted(diff)[:5])
    return set(diff[str(eid)]['changed'])
CASES = [(['--move', '303699', '1', '0', '0'], 303699, {'.m_instOrigin[0]'}),
         (['--rotate', '303700', '90'], 303700, {'.m_RefDir[0]', '.m_RefDir[1]'}),
         (['--set-string', '303696', 'Mark', 'zz1'], 303696, {'.m_pParamValueSetAString.obj.m_paramSet[0].m_value'})]
with tempfile.TemporaryDirectory() as t:
    for i, (ops, eid, want) in enumerate(CASES):
        o = os.path.join(t, 'o%d.rte' % i); p = run('edit', S, '-o', o, *ops)
        assert p.returncode == 0 and os.path.exists(o), (ops, (p.stdout + p.stderr)[-300:])
        got = changed(o, eid); assert got == want, (ops, 'fields changed', sorted(got), 'expected', sorted(want))
print('ok')
