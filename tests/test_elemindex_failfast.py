"""imap_failfast raises instead of hanging when a pool worker is killed mid-task (fails without the helper: plain pool.imap waits for ever)."""
import os, sys, signal, multiprocessing as mp
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import pytest
from rvtballet.elemindex import imap_failfast

def _job(x):
    if x == 3: os.kill(os.getpid(), signal.SIGKILL)
    import time; time.sleep(0.05); return x

def test_dead_worker_raises():
    with mp.get_context('fork').Pool(2) as pool:
        with pytest.raises(RuntimeError, match='worker died'):
            list(imap_failfast(pool, _job, range(8), poll=0.5))

def test_normal_results():
    with mp.get_context('fork').Pool(2) as pool:
        assert list(imap_failfast(pool, abs, [-1, -2, 3], poll=0.5)) == [1, 2, 3]

def test_chunked_results_in_order():
    """c3x-opusdiag 11-28: chunksize > 1 (elemindex.build uses 4) made pool.imap return a plain generator: AttributeError 'next'"""
    with mp.get_context('fork').Pool(2) as pool:
        assert list(imap_failfast(pool, abs, [-x for x in range(11)], chunksize=4, poll=0.5)) == list(range(11))

def test_chunked_dead_worker_raises():
    with mp.get_context('fork').Pool(2) as pool:
        with pytest.raises(RuntimeError, match='worker died'):
            list(imap_failfast(pool, _job, range(8), chunksize=3, poll=0.5))
