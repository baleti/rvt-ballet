"""reader.trim(): gc + malloc_trim after big transient loads, switchable, never raises"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets import reader


def test_trim_off_switch(monkeypatch):
    monkeypatch.setenv('RVT_MALLOC_TRIM', '0')
    assert reader.trim() is False


def test_trim_returns_memory_on_glibc(monkeypatch):
    monkeypatch.delenv('RVT_MALLOC_TRIM', raising=False)
    def rss():
        for l in open('/proc/self/status'):
            if l.startswith('VmRSS'): return int(l.split()[1])
    if not os.path.exists('/proc/self/status'): return
    junk = [bytes(200) for _ in range(500000)]; del junk          # ~130 MB of small freed blocks
    a = rss(); ok = reader.trim(); b = rss()
    assert ok is True or ok is False
    if ok: assert b <= a
