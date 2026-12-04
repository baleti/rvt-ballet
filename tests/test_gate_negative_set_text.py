"""c2x-rvtquery 2026-12-04: ESCAPE hunt on set_text. RVT_TEXT_HEADER=1: only 10 bit flips inside the first 12300 bytes (file header, stream directory: the part a 27.7 MB recompression does not make random flips likely to hit). Needs a VALID set_text output and its original (public Autodesk sample, local only):
RVT_TEXT_ORIG = the untouched sample, RVT_TEXT_SAVED = the file tools/rvtsave_inplace_settext.py produced from it (set_text on TextNote RVT_TEXT_EID, default 924585). Skipped when absent.
The valid output must be accepted first (so refusals prove something); then every tampered variant (bit flips, truncate, append, zero block, under-declared or wrong-id manifest) must be refused by save_overwrite with the original byte-identical."""
import os, sys, shutil, hashlib, random, tempfile
_T = tempfile.mkdtemp(); os.environ["SAVEGATE_JOURNAL"] = _T + "/j"; os.environ["SAVEGATE_CACHE"] = _T + "/c"; os.environ["RVTBALLET_ALLOW_OVERWRITE"] = "1"; os.environ["RVTBALLET_EDIT_BACKEND"] = "rvtedit"
open(_T + "/g.json", "w").write('{"rvt": {"*": "open"}}'); os.environ["SAVEGATE_GATE"] = _T + "/g.json"
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [os.path.expanduser("~/src/savegate"), os.path.join(HERE, "..")]
ORIG = os.path.expanduser(os.environ.get("RVT_TEXT_ORIG", "~/rvt-research/corpus/2024/43_Snowdon_Towers_Sample_Structural.rvt")); SAVED = os.path.expanduser(os.environ.get("RVT_TEXT_SAVED", ""))
EID = int(os.environ.get("RVT_TEXT_EID", "924585"))
if not (os.path.isfile(ORIG) and os.path.isfile(SAVED)): print("SKIP no sample or no valid set_text output"); sys.exit(0)
from rvtballet import save
S = lambda f: hashlib.sha256(open(f, "rb").read()).hexdigest()
p = _T + "/t.rvt"; shutil.copy(ORIG, p); h0 = S(p); nb = open(SAVED, "rb").read(); n = len(nb); random.seed(90)
good = {"modified": ["el:%d" % EID]}
cases = []
HDR = os.environ.get("RVT_TEXT_HEADER") == "1"
for _ in range(10 if HDR else 12):
    o = random.randrange(12300 if HDR else n); b = bytearray(nb); b[o] ^= 1 << random.randrange(8); cases.append(("flip@%d" % o, bytes(b), good))
if not HDR: cases += [("truncate", nb[:-100], good), ("append", nb + b"\x00" * 16, good), ("zero4k", nb[:n // 2] + b"\x00" * 4096 + nb[n // 2 + 4096:], good),
          ("undeclared", nb, {}), ("wrong-id", nb, {"modified": ["el:%d" % (EID + 1)]})]
def attempt(data, manifest):
    ss = save.SaveSessions(); ss.doc("m", p)
    try: save.save_overwrite(ss, "m", p, new_bytes=data, manifest=manifest); return True
    except Exception: return False
assert attempt(nb, good), "valid set_text output refused (false positive): refusals below would prove nothing"
shutil.copy(ORIG, p)
esc = []
for label, data, mf in cases:
    if attempt(data, mf): esc.append(label); shutil.copy(ORIG, p); continue
    assert S(p) == h0, "original changed after refused " + label
print("set_text negatives:", len(cases), "refused" if not esc else "ESCAPES: %s" % esc)
assert not esc, "ESCAPE: " + ",".join(esc)
