"""c2x-rvtquery 2026-11-20: ESCAPE hunt on a unicode set_link_path output (HVAC 2024 sample symbol 1363937): tampered outputs and wrong manifests must be refused, original byte-identical; the valid one is accepted first. Skips without the sample."""
import os, sys, shutil, hashlib, random, tempfile, subprocess
_T = tempfile.mkdtemp(); os.environ["SAVEGATE_JOURNAL"] = _T + "/j"; os.environ["SAVEGATE_CACHE"] = _T + "/c"; os.environ["RVTBALLET_ALLOW_OVERWRITE"] = "1"; os.environ["RVTBALLET_EDIT_BACKEND"] = "rvtedit"
open(_T + "/g.json", "w").write('{"rvt": {"*": "open"}}'); os.environ["SAVEGATE_GATE"] = _T + "/g.json"
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, ".."))
SRC = os.path.expanduser(os.environ.get("RVT_LINK_SAMPLE", "~/c3x-tmp/cy/ctl_42_Snowdon_Towers_Sample_HVAC.rvt"))
if not os.path.exists(SRC): print("SKIP no sample"); sys.exit(0)
from rvtballet import save
S = lambda f: hashlib.sha256(open(f, "rb").read()).hexdigest()

p = _T + "/t.rvt"; shutil.copy(SRC, p); h0 = S(p)
os.environ["RVTBALLET_ENABLE_LINKPATH"] = "1"
for q in ("~/rvt-research/edit-lab", "~/rvt-research", "~/src/savegate", "~/src/rvt-extract"): sys.path.insert(0, os.path.expanduser(q))
from rvtballet import edit
nb = bytes(edit.apply(open(SRC, "rb").read(), [{"op": "set_link_path", "eid": 1363937, "value": "Geb\u00e4ude_\u00dcn\u00efc\u00f6de\\\u5efa\u7bc9.rvt"}])); n = len(nb); random.seed(20)
good = {"modified": ["el:1363937"]}
cases = []
for _ in range(10):
    o = random.randrange(n); b = bytearray(nb); b[o] ^= 1 << random.randrange(8); cases.append(("flip@%d" % o, bytes(b), good))
cases += [("truncate", nb[:-100], good), ("append", nb + b"\x00" * 16, good), ("zero4k", nb[:n // 2] + b"\x00" * 4096 + nb[n // 2 + 4096:], good),
          ("wrong-id", nb, {"modified": ["el:1363938"]}), ("undeclared", nb, {})]
def attempt(data, manifest):
    ss = save.SaveSessions(); ss.doc("m", p)
    try: save.save_overwrite(ss, "m", p, new_bytes=data, manifest=manifest); return True
    except Exception: return False
assert attempt(nb, good), "valid link path edit refused (false positive)"
shutil.copy(SRC, p)
esc = []
for label, data, mf in cases:
    if attempt(data, mf): esc.append(label); shutil.copy(SRC, p); continue
    assert S(p) == h0, "original changed after refused " + label
print("link-path negatives:", len(cases), "refused" if not esc else "ESCAPES: %s" % esc)
assert not esc, "ESCAPE: " + ",".join(esc)
