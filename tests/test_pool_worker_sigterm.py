"""A forked pool worker must not keep the parent's Python-level SIGTERM handler (c5x-rvtmatrix, e71f0dd).
Parent handlers (rvt_one_edit installs one) run only when the interpreter regains control; a worker blocked in a futex never runs it and Pool.terminate() joined forever."""
import os, signal, multiprocessing as mp, tempfile
from rvtballet import fastquery

def _handler(sig):
    return sig == signal.SIG_DFL

def _probe(_):
    return signal.getsignal(signal.SIGTERM) == signal.SIG_DFL

def test_fastquery_winit_resets_sigterm():
    f = tempfile.NamedTemporaryFile(); fastquery._G['path'] = f.name
    old = signal.signal(signal.SIGTERM, lambda *a: None)      # parent handler, inherited by fork
    try:
        with mp.get_context('fork').Pool(2, initializer=fastquery._winit) as p:
            assert all(p.map(_probe, range(4)))
    finally:
        signal.signal(signal.SIGTERM, old); fastquery._G.pop('fd', None)
