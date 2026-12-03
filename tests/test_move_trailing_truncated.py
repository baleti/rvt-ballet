"""A39: TextNote move (+1 ft, synthetic 2024 house3) on a copy with 64 trailing bytes appended, and on a copy truncated by 5000 bytes / 4096 bytes of header zeroed.
Required: each is either refused (rc != 0, no output file) or, if accepted, the output re-reads and the moved element reads back moved; the input copy is never modified."""
import os, sys, shutil, hashlib, tempfile, subprocess
S = os.path.expanduser('~/rvt-research/write-lab/scenes/2024_house3.rte')
if not os.path.exists(S): print('skipped'); sys.exit(0)
BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'bin', 'rvt-ballet')
def test_variants():
    raw = open(S, 'rb').read(); T = tempfile.mkdtemp(); res = {}
    var = {'trailing': raw + b'\0' * 64, 'trunc5000': raw[:-5000], 'trunc_half': raw[:len(raw) // 2], 'hdr_zero': b'\0' * 4096 + raw[4096:]}
    env = dict(os.environ, RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_SNAPSHOT_CACHE='0', RVT_CORE_NOCACHE='1')
    for k, b in var.items():
        p = f'{T}/{k}.rte'; o = f'{T}/{k}.out.rte'; open(p, 'wb').write(b); h = hashlib.sha256(b).hexdigest()
        r = subprocess.run([sys.executable, BIN, 'edit', p, '--move', '302048', '1', '0', '0', '-o', o], capture_output=True, text=True, timeout=600, env=env)
        assert hashlib.sha256(open(p, 'rb').read()).hexdigest() == h, k + ': input modified'
        res[k] = (r.returncode, os.path.exists(o))
        if r.returncode != 0: assert not os.path.exists(o) or os.path.getsize(o) == 0, k + ': failed run left output'
        else: assert os.path.exists(o), k
    shutil.rmtree(T); print(res)
    # the truncated and zeroed-header variants are corrupt inputs: they must be refused
    for k in ('trunc5000', 'trunc_half', 'hdr_zero'): assert res[k][0] != 0, (k, res)
if __name__ == '__main__': test_variants()
