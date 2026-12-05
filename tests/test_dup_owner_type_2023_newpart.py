"""rvt_dup_owner_type, Revit 2023 NEW-PARTITION mode (c3x-opusdiag 2026-12-05, queue 114).
Revit 2023 duplicates a type of an edited Family by writing the Family + members + source type as superseding copies into a new
Partitions/N+1 with a new save episode (Revit twins q106/q107i); the lab build of that layout passed the VM (cases108/109).
Checks: the mode needs its own opt-in (see test_dup_owner_type_refusals), the positive path leaves the seed byte-identical and adds
exactly one partition stream, and SIGTERM in the middle of the build (after the stub partition exists) leaves no output and no temp dir.
Slow (one model build, ~3 GB, ~10 min each): RVT_SLOW=1. Autodesk 2023 sample; skipped when absent."""
import glob, hashlib, os, signal, subprocess, sys, tempfile, time, pytest
H = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); T = os.path.join(H, 'tools', 'rvt_dup_owner_type.py')
S23 = os.path.expanduser('~/rvt-research/corpus/2023/37_rst_advanced_sample_project.rvt')
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
slow = pytest.mark.skipif(not os.path.exists(S23) or os.environ.get('RVT_SLOW') != '1', reason='sample absent or RVT_SLOW unset')
ENV = dict(os.environ, RVTBALLET_DUP_OWNER_TYPE='1', RVTBALLET_DUP_OWNER_TYPE_2023='1', RVT_CORE_NOCACHE='1')

def streams(p):
    sys.path[:0] = [os.path.join(H, 'tools'), os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research')]
    import cfb
    return {n: bytes(s.data) for n, s in cfb.CFB(open(p, 'rb').read()).streams().items()}

@slow
def test_2023_positive_adds_one_partition_seed_untouched():
    d = tempfile.mkdtemp(); o = os.path.join(d, 'out.rvt'); before = sha(S23)
    r = subprocess.run([sys.executable, T, S23, o, '275350', 'WL t23 test'], capture_output=True, text=True, env=ENV)
    assert r.returncode == 0 and r.stdout.startswith('ok '), r.stdout + r.stderr
    assert sha(S23) == before and os.listdir(d) == ['out.rvt']
    a, b = streams(S23), streams(o)
    new = set(b) - set(a)
    assert new == {'Partitions/10'} and not set(a) - set(b), sorted(new)
    # the element partition the seed has and every non-bookkeeping stream stay byte-identical (the edit lives only in the new partition)
    changed = {n for n in a if a[n] != b[n]}
    # measured on the product output q108a (== lab e37b, VM cases108/109 PASS): exactly these 5 bookkeeping streams change
    assert changed == {'BasicFileInfo', 'Global/DocumentIncrementTable', 'Global/History', 'Global/ElemTable', 'Global/Latest'}, sorted(changed)
    # chained duplicate (queue 115): the output now has 2 element partitions -> clean refusal at the partition gate, output untouched
    o2 = os.path.join(d, 'chain.rvt'); h = sha(o)
    r2 = subprocess.run([sys.executable, T, o, o2, '275350', 'WL t23 chain'], capture_output=True, text=True, env=ENV)
    assert r2.returncode and 'element partitions' in r2.stderr and not os.path.exists(o2) and sha(o) == h, r2.stderr

@slow
def test_2023_sigterm_mid_build_leaves_nothing():
    d = tempfile.mkdtemp(); o = os.path.join(d, 'o.rvt'); before = sha(S23)
    p = subprocess.Popen([sys.executable, T, S23, o, '275350', 'WL t23 sig'], env=ENV, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    t0 = time.time()
    while p.poll() is None and time.time() - t0 < 1800 and not glob.glob(os.path.join(d, 'dupown_*', 's0.rvt')): time.sleep(0.5)
    assert p.poll() is None, 'tool ended before the stub step: ' + p.stderr.read()
    time.sleep(5); p.send_signal(signal.SIGTERM); err = p.communicate(timeout=300)[1]
    assert p.returncode and not os.path.exists(o) and not glob.glob(os.path.join(d, 'dupown_*')), (os.listdir(d), err[-300:])
    assert sha(S23) == before
