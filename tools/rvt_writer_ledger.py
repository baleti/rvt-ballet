"""Provenance ledger of files written by the add-wall writer (c4x-rvtdiff 376).
VM verdicts (374/374b/375): a SECOND writer add on an output that already carries a writer-added wall either swaps the two walls'
bounding boxes (plain front insert) or makes Revit silently drop the new walls (any other placement); every offline check passed.
Until that is solved, an add whose source is a known writer output is refused. Content cannot tell the two apart (the id list of a
writer output is just the Revit one plus one id), so the ledger records the sha256 of every output. Weakness: a writer output that was
re-saved by Revit has a new hash and is accepted (it is a Revit-saved base again, which is verified). RVT_ADD_CHAINED_FORCE=1 overrides (lab)."""
import hashlib, os

def _path():
    return os.environ.get('RVT_WRITER_LEDGER') or os.path.join(os.path.expanduser('~/.cache/rvt-ballet'), 'writer_outputs.sha256')

def sha(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''): h.update(b)
    return h.hexdigest()

def known(path):
    p = _path()
    if not os.path.exists(p): return False
    return sha(path) in set(open(p).read().split())

def record(path):
    p = _path(); os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'a') as f: f.write(sha(path) + '\n')

def refuse_if_chained(src):
    """exit text for the caller, or None"""
    if os.environ.get('RVT_ADD_CHAINED_FORCE') == '1': return None
    if known(src):
        return 'REFUSED: the input is itself an output of the add writer; a second add on it was dropped or mis-paired by Revit in the VM (swapped bounding boxes / missing walls); add to a Revit-saved file instead; nothing written'
    return None
