"""c4x-rvtmatrix 224: in-place SAVE! when the target path is (a) a symlink to the real file, (b) one of two hard links to the same inode. Allowed: clean refusal with every name byte-identical to the original, or a save after which every name is either the byte-identical original or a complete file that passes `rvt-ballet check`, with a backup equal to the original. Never a torn/half-written file, never a lost link target. Env SK_SRC/SK_YEAR/SK_ID. Public sample only (skips if absent)."""
import os, sys, shutil, hashlib, subprocess, tempfile
S = os.path.expanduser(os.environ.get("SK_SRC") or "~/rvtfix/corpus/2024/42_Snowdon_Towers_Sample_HVAC.rvt"); YEAR = os.environ.get("SK_YEAR", "2024"); EID = os.environ.get("SK_ID", "1365188")
if not os.path.exists(S): print("skipped"); sys.exit(0)
BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin", "rvt-ballet")
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
T = tempfile.mkdtemp()
try:
    for kind in ("symlink", "hardlink"):
        D = T + "/" + kind; os.makedirs(D); real = D + "/real.rvt"; shutil.copy(S, real); before = sha(real)
        P = D + "/edit.rvt"
        (os.symlink if kind == "symlink" else os.link)(real, P)
        open(D + "/gate.json", "w").write('{"rvt": {"%s": "open"}}' % YEAR)
        env = dict(os.environ, SAVEGATE_JOURNAL=T + "/j", SAVEGATE_CACHE=T + "/c" + kind, RVTBALLET_ALLOW_OVERWRITE="1", SAVEGATE_GATE=D + "/gate.json", RVTPLAT_MEM_GB=os.environ.get("RVTPLAT_MEM_GB", "8"))
        r = subprocess.run([BIN, "edit", P, "--in-place", "--set-string", EID, "Mark", "lnk"], capture_output=True, text=True, env=env, timeout=1500)
        print(kind, "rc", r.returncode, (r.stdout + r.stderr)[-200:].replace("\n", " "), flush=True)
        names = [real, P]; changed = [sha(n) != before for n in names]
        print(kind, "changed", changed, "link kept", os.path.islink(P) if kind == "symlink" else os.stat(P).st_nlink, flush=True)
        for n in names:
            assert os.path.exists(n), kind + ": a name was lost: " + n
            if sha(n) != before: assert subprocess.run([BIN, "check", n], capture_output=True).returncode == 0, "ESCAPE: " + kind + " name is a changed file that fails check"
        if any(changed):
            bk = [os.path.join(dp, f) for base in (D + "/.savegate", T + "/c" + kind) if os.path.isdir(base) for dp, _, fs in os.walk(base) for f in fs if not f.endswith(".part")]
            assert any(sha(b) == before for b in bk), "ESCAPE: " + kind + " overwritten with no backup of the original"
        else:
            assert r.returncode != 0, kind + ": rc 0 but nothing saved"
        assert not [f for f in os.listdir(D) if f not in ("real.rvt", "edit.rvt", "gate.json", ".savegate")], kind + ": stray files " + str(os.listdir(D))
    print("OK symlink + hardlink in-place")
finally:
    shutil.rmtree(T, ignore_errors=True)
