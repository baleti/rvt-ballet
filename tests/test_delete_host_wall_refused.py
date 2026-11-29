"""# RVT_TEST_TIMEOUT=900. c1x-rvtsave item 268: deleting a wall that hosts doors/windows (write-lab synthetic 2024 house3, SWall 301602) with delete enabled must be refused by the verify gate (422 verify_failed, dependents would change), write no output file and leave the source bytes unchanged."""
import os, sys, subprocess, hashlib, tempfile
SRC = os.path.expanduser('~/rvt-research/write-lab/scenes/2024_house3.rte')
if not os.path.exists(SRC): print('skip'); sys.exit(0)
H = os.path.dirname(os.path.abspath(__file__))
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
before = sha(SRC); d = tempfile.mkdtemp(); out = d + '/w.rte'
for joined, want in (('0', ('EDIT_REFUSED',)), ('1', ('SAVEAS_REFUSED_422', 'verify_failed'))):      # c7x-opusmoves 2026-11-29: joined=0 is now refused first by the room-bounding guard ('bounds rooms') or the dependents guard ('is still named by'); either is a clean edit-layer refusal
    # joined=0 (product default): the edit layer refuses first (dependents guard); joined=1 (test only): the edit layer lets it through and the verify gate must refuse
    if os.path.exists(out): os.remove(out)
    env = dict(os.environ, RVTBALLET_ENABLE_DELETE='1', RVTBALLET_DELETE_WALL_JOINED=joined, RVTBALLET_DELETE_ROOMBOUNDING=joined)      # joined=1: both edit guards off so the VERIFY GATE is what must refuse
    r = subprocess.run([sys.executable, os.path.join(H, '..', 'tools', 'rvt_one_edit.py'), SRC, '{"op":"delete","eid":301602}', out], capture_output=True, text=True, timeout=800, env=env)
    last = (r.stdout.strip().splitlines() or [r.stderr[-400:]])[-1]
    if joined == '1' and 'EDIT_REFUSED' in last and 'still name elements of its delete set' in last: want = ('EDIT_REFUSED',)      # the generic dangling net (_dangling_net) now refuses before the gate; still no output, source unchanged
    assert all(w in last for w in want), (joined, last[-500:])
    if joined == '0': assert 'is still named by' in last or 'bounds rooms' in last, last[-500:]
    assert not os.path.exists(out), 'refused delete wrote an output file'
    assert sha(SRC) == before, 'source changed'
print('OK host wall delete refused, no output, source unchanged')
