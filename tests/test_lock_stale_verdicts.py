"""Stale-lock verdicts: never two writers. Same host: a LIVE pid keeps its lock for days (a slow save, a suspended laptop); a dead pid frees it at once. Other host: pid cannot be probed, fresh = live, old = stale."""
import os, sys, json, time, socket, pytest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_savegate import sg, mk
from savegate.guard import Lock

H = 3600


def verdict(tmp_path, host, pid, age):
    p = mk(tmp_path); l = Lock(p)
    open(l.lp, 'w').write(json.dumps({'pid': pid, 'host': host, 'time': time.time() - age}))
    try: return l._stale()
    finally: os.remove(l.lp)


def test_verdicts(tmp_path):
    me = socket.gethostname(); live = os.getpid(); dead = 999999
    assert verdict(tmp_path, me, dead, 5) is True                    # dead pid, this host
    assert verdict(tmp_path, me, live, 5) is False                   # live pid, fresh
    assert verdict(tmp_path, 'otherhost', dead, 5) is False          # other host: cannot probe, fresh = live
    assert verdict(tmp_path, 'otherhost', live, 7 * H) is True       # other host, older than 6 h
    assert verdict(tmp_path, me, live, 7 * H) is False               # LIVE local pid 7 h old: a slow/suspended save must not be taken over
    assert verdict(tmp_path, me, live, 8 * 24 * H) is True           # pid reuse after weeks: finally stale
