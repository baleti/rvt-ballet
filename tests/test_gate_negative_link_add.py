"""c2x-rvtquery 2026-11-19: ESCAPE hunt on link ADD. Public Autodesk 2024 HVAC sample (RVT_LINK_SAMPLE, default ~/c3x-tmp/cy/ctl_42_Snowdon_Towers_Sample_HVAC.rvt; skipped if absent).
rvt_add_link_all output (+3 records) is tampered (bit flips inside the file, truncate, append, zero block); each must be refused by save_overwrite with the original byte-identical.
Also: manifest that under-declares the added ids (2 of 3) or names a wrong id must be refused. The VALID add must be accepted first (2026-11-20: the earlier part_header false positive no longer occurs), so each later refusal is for the tamper reason."""
import os, sys, shutil, hashlib, random, tempfile, subprocess
_T = tempfile.mkdtemp(); os.environ["SAVEGATE_JOURNAL"] = _T + "/j"; os.environ["SAVEGATE_CACHE"] = _T + "/c"; os.environ["RVTBALLET_ALLOW_OVERWRITE"] = "1"; os.environ["RVTBALLET_EDIT_BACKEND"] = "rvtedit"
open(_T + "/g.json", "w").write('{"rvt": {"*": "open"}}'); os.environ["SAVEGATE_GATE"] = _T + "/g.json"
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, ".."))
SRC = os.path.expanduser(os.environ.get("RVT_LINK_SAMPLE", "~/c3x-tmp/cy/ctl_42_Snowdon_Towers_Sample_HVAC.rvt"))
if not os.path.exists(SRC): print("SKIP no sample"); sys.exit(0)
from rvtballet import save
S = lambda f: hashlib.sha256(open(f, "rb").read()).hexdigest()
p = _T + "/t.rvt"; shutil.copy(SRC, p); h0 = S(p); out = _T + "/o.rvt"
r = subprocess.run([sys.executable, os.path.join(HERE, "..", "tools", "rvt_add_link_all.py"), p, out, "--src", "1363937"], capture_output=True, text=True, cwd=_T)
if r.returncode or not os.path.exists(out): print("SKIP add tool unavailable:", (r.stdout + r.stderr)[-200:]); sys.exit(0)
nb = open(out, "rb").read(); n = len(nb); ids = [1542917, 1542918, 1542919]; random.seed(19)
good = {"added": ["el:%d" % i for i in ids]}
cases = []
for _ in range(10):
    o = random.randrange(n); b = bytearray(nb); b[o] ^= 1 << random.randrange(8); cases.append(("flip@%d" % o, bytes(b), good))
cases += [("truncate", nb[:-100], good), ("append", nb + b"\x00" * 16, good), ("zero4k", nb[:n // 2] + b"\x00" * 4096 + nb[n // 2 + 4096:], good),
          ("under-declared", nb, {"added": ["el:%d" % i for i in ids[:2]]}), ("wrong-id", nb, {"added": ["el:%d" % i for i in ids[:2]] + ["el:1542999"]}), ("undeclared", nb, {})]
def attempt(data, manifest):
    ss = save.SaveSessions(); ss.doc("m", p)
    try: save.save_overwrite(ss, "m", p, new_bytes=data, manifest=manifest); return True
    except Exception: return False
assert attempt(nb, good), "valid link add refused (false positive): refusals below would prove nothing"
shutil.copy(SRC, p)
esc = []
for label, data, mf in cases:
    if attempt(data, mf): esc.append(label); shutil.copy(SRC, p); continue
    assert S(p) == h0, "original changed after refused " + label
print("link-add negatives:", len(cases), "refused" if not esc else "ESCAPES: %s" % esc)
assert not esc, "ESCAPE: " + ",".join(esc)
