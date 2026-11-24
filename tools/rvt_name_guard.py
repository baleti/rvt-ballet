"""c6x-rvtwrite: refuse an ADD whose Level/Grid name already exists in the file (Revit enforces unique level and grid names; a duplicate written by us would at best be renamed on open, at worst trip a repair). Uses the read-only 'rvt-ballet levels|grids --tsv' query. usage: from rvt_name_guard import require_free; require_free(base, 'levels', 'My Level')"""
import subprocess, sys, os
def names(path, kind):
    exe = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'rvt-ballet')
    r = subprocess.run([exe, kind, path, '--tsv'], capture_output=True, text=True, timeout=900)
    if r.returncode: raise SystemExit('REFUSED: cannot read existing %s (%s); nothing written' % (kind, r.stderr.strip()[:100]))
    lines = [l for l in r.stdout.splitlines() if l.strip()]
    if kind == 'sheets': return {x[1].strip().casefold() for x in (l.split('\t') for l in lines[1:]) if len(x) > 1}      # sheets: id, number, name, ... (the NUMBER must be unique)
    if kind == 'grids': return {l.split('\t')[0].strip().casefold() for l in lines}      # grids --tsv prints one name per line, no header
    return {x[1].strip().casefold() for x in (l.split('\t') for l in lines[1:]) if len(x) > 1}      # levels: id, name, elevation with a header
FORBIDDEN = '\\:{}[]|;<>?`~'      # Revit refuses these in level, grid, view and sheet names ("Name cannot contain ...")
def require_valid(kind, name):
    """c4x-opusadds 2026-11-24: refuse a name Revit itself would never store (forbidden characters, control characters, blank, or
    leading/trailing whitespace); the ADD generators wrote such names without complaint (g29 e4..e9)."""
    bad = sorted({c for c in name if c in FORBIDDEN or ord(c) < 0x20 or ord(c) == 0x7f})
    if bad: raise SystemExit('REFUSED: %s name %r contains character(s) Revit does not allow in names %r; nothing written' % (kind[:-1], name, ''.join(bad)))
    if not name.strip() or name != name.strip(): raise SystemExit('REFUSED: %s name %r is blank or has leading/trailing whitespace; nothing written' % (kind[:-1], name))
def require_free(path, kind, name):
    require_valid(kind, name)
    if name.strip().casefold() in names(path, kind): raise SystemExit('REFUSED: a %s named %r already exists; nothing written' % (kind[:-1], name))
