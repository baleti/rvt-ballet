"""c2x-opusadds q62: deleting a floor that OUR floor ADD wrote (records in partition members of their own) emptied those members but kept them in the
stream. The decoded content equalled the Autodesk vendor file and the verify reported 0 unexpected differences, yet Revit 2025 refused to open the
output (CorruptModelException 'needs to be recovered', VM c2x-q62j). The save gate must refuse any partition member that decodes to 0 bytes when
the source member did not.
Needs the local floor-ADD output on the Autodesk Snowdon Structural 2025 sample (RVT_Q62_BASE, our product floor 1032724) and, for the unit
check, the bad output kept from the escape (RVT_Q62_BAD); each part skips when its file is absent."""
import os, subprocess, sys, hashlib, pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
BASE = os.path.expanduser(os.environ.get('RVT_Q62_BASE', '~/c2x-opusadds-work/ff25p/prodfit25.rvt'))
BAD = os.path.expanduser(os.environ.get('RVT_Q62_BAD', '~/c2x-opusadds-work/q62/dlfl.rvt'))
CLI = os.path.join(os.path.dirname(__file__), '..', 'rvt-ballet')


@pytest.mark.skipif(not (os.path.exists(BASE) and os.path.exists(BAD)), reason='local q62 pair not present')
def test_gate_flags_empty_member():
    from rvtballet import save
    src, bad = open(BASE, 'rb').read(), open(BAD, 'rb').read()
    assert save._empty_members_new(bad, src).startswith('Partitions/22 member ')
    assert save._empty_members_new(src, src) == ''
    with pytest.raises(save.OutputUnreadable):
        save._refuse_bad_output(bad, ref=src)


@pytest.mark.skipif(not os.path.exists(BASE), reason='local floor ADD output not present')
def test_delete_own_floor_refused(tmp_path):
    out = tmp_path / 'o.rvt'; h = hashlib.sha256(open(BASE, 'rb').read()).hexdigest()
    env = {**os.environ, 'RVTBALLET_ENABLE_DELETE': '1', 'RVTBALLET_DELETE_ANY': '1', 'RVT_CORE_NOCACHE': '1', 'RVTBALLET_DROP_EMPTY_MEMBERS': '0'}   # 81fd1b8: default drops the members on 2025; '0' keeps the refusal this test pins
    r = subprocess.run([CLI, 'edit', BASE, '--delete', '1032724', '-o', str(out)], capture_output=True, text=True, timeout=3000, env=env)
    assert r.returncode != 0 and not out.exists(), (r.stdout[-300:], r.stderr[-300:])
    assert hashlib.sha256(open(BASE, 'rb').read()).hexdigest() == h
    if 'too_big' in r.stdout + r.stderr: pytest.skip('host memory too low for this 28 MB save (refused before the gate)')
    assert 'empty compressed member' in (r.stdout + r.stderr), (r.stdout[-300:], r.stderr[-300:])
    assert hashlib.sha256(open(BASE, 'rb').read()).hexdigest() == h
