"""Command-bar edit verbs of the viewer (move, rotate, set, delete, undo, pending, save, saveas).
The browser sends the raw line and the selected element ids; parsing, unit conversion and refusal text live here so they are testable
headless. Every verb ends in the SAME pending-edit machinery as the inspector buttons (save.add_edits); nothing is written before Save."""
import os, re

UNITS = {'ft': 1.0, 'feet': 1.0, "'": 1.0, 'm': 1 / 0.3048, 'mm': 1 / 304.8, 'cm': 1 / 30.48, 'in': 1 / 12.0, '"': 1 / 12.0}
VERBS = {'move': 'move', 'mv': 'move', 'rotate': 'rotate', 'ro': 'rotate', 'delete': 'delete', 'de': 'delete', 'del': 'delete', 'set': 'set',
         'undo': 'undo', 'pending': 'pending', 'save': 'save', 'saveas': 'saveas'}
MAX_MOVE_FT = 10000.0      # the writer's VM-verified limit (see `edit --list-ops`)
_NUM = re.compile(r'^([+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)\s*([a-zA-Z\'"]*)$')


class CmdError(Exception): pass


def verb_of(line):
    """verb for a command-bar line (a leading ':' or '/' is dropped), or None when it is not one of ours"""
    t = line.strip().lstrip(':/').strip().split(None, 1)
    return VERBS.get(t[0].lower()) if t else None


def _tokens(s):
    out = []
    for m in re.finditer(r'"([^"]*)"|\'([^\']*)\'|([^\s,]+)', s):
        out.append((m.group(1) if m.group(1) is not None else m.group(2) if m.group(2) is not None else m.group(3), m.group(3) is None))
    return out


def parse_lengths(args, n, what):
    """up to n lengths (default unit feet; suffix ft/m/mm/cm/in on a number or one trailing unit word for all); returns n floats in feet"""
    toks = [t for t, _ in _tokens(args)]
    unit = None
    if toks and toks[-1].lower() in UNITS: unit = toks.pop().lower()
    if not toks: raise CmdError('%s needs numbers, e.g. %s' % (what, what + ' 1 0 0 m'))
    if len(toks) > n: raise CmdError('%s takes at most %d numbers, got %d' % (what, n, len(toks)))
    vals = []
    for t in toks:
        m = _NUM.match(t)
        if not m: raise CmdError('%r is not a number (units: ft m mm cm in)' % t)
        u = m.group(2).lower() or unit or 'ft'
        if u not in UNITS: raise CmdError('unknown unit %r (use ft, m, mm, cm or in)' % m.group(2))
        v = float(m.group(1)) * UNITS[u]
        if v != v or abs(v) == float('inf'): raise CmdError('%r is not a finite number' % t)
        vals.append(v)
    return vals + [0.0] * (n - len(vals))


def parse(line, eids):
    """-> (verb, ops, text). ops are viewer edit dicts (one per selected element); CmdError carries the user-facing refusal"""
    line = line.strip().lstrip(':/').strip(); head, _, args = line.partition(' '); verb = VERBS.get(head.lower()); args = args.strip()
    if verb is None: raise CmdError('unknown command: ' + head)
    if verb in ('undo', 'pending', 'save'):
        if args: raise CmdError('%s takes no arguments' % verb.upper())
        return verb, [], ''
    if verb == 'saveas':
        if not args: raise CmdError('SAVEAS <absolute path ending in .rvt>')
        return verb, [], args.strip('"\'')
    if not eids: raise CmdError('select something first (SELECT ...)')
    if verb == 'move':
        d = parse_lengths(args, 3, 'MOVE')
        if max(abs(x) for x in d) > MAX_MOVE_FT: raise CmdError('MOVE: offsets above %d ft are refused' % MAX_MOVE_FT)
        return verb, [{'op': 'move', 'eid': e, 'dx': d[0], 'dy': d[1], 'dz': d[2]} for e in eids], 'move by %.6g, %.6g, %.6g ft' % tuple(d)
    if verb == 'rotate':
        m = re.match(r'^([+-]?(?:\d+\.?\d*|\.\d+))\s*(deg|degrees)?$', args, re.I)
        if not m: raise CmdError('ROTATE <degrees>, e.g. ROTATE 30')
        deg = float(m.group(1))
        if abs(deg) > 360: raise CmdError('ROTATE: |angle| must be at most 360 degrees')
        return verb, [{'op': 'rotate', 'eid': e, 'deg': deg} for e in eids], 'rotate by %.6g degrees' % deg
    if verb == 'delete':
        if args: raise CmdError('DELETE takes no arguments (it acts on the selection)')
        if os.environ.get('RVTBALLET_ENABLE_DELETE') != '1': raise CmdError('DELETE is experimental and switched off on this server (RVTBALLET_ENABLE_DELETE=1 enables it); nothing was recorded')
        return verb, [{'op': 'delete', 'eid': e} for e in eids], 'delete'
    if verb == 'set':
        tk = _tokens(args)
        if len(tk) < 2: raise CmdError('SET <Parameter> <value>   (quote names with spaces: SET "Type Mark" 5)')
        (val, vq), param = tk[-1], ' '.join(t for t, _ in tk[:-1])
        if not param.strip(): raise CmdError('SET needs a parameter name')
        num = None if vq else (float(val) if re.match(r'^[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?$', val) else None)
        return 'set', [{'op': 'set_num', 'eid': e, 'param': param, 'value': num, 'fallback': {'op': 'set_string', 'eid': e, 'param': param, 'value': val}, 'intform': {'op': 'set_num', 'eid': e, 'param': param, 'value': int(num), 'kind': 'Int'} if num == int(num) and abs(num) < 2 ** 31 and re.match(r'^[+-]?\d+$', val) else None} if num is not None
                       else {'op': 'set_string', 'eid': e, 'param': param, 'value': val} for e in eids], 'set %s = %s' % (param, val)


def _group(saves, mid, n_after, size): saves.__dict__.setdefault('_guicmd_groups', {}).setdefault(mid, []).append((n_after, size))


def undo_last(saves, savemod, mid, src):
    """undo the WHOLE last command-bar command (one op per selected element), else one op; used by the UNDO verb and the toolbar button"""
    e = saves.edits(mid)
    grp = saves.__dict__.setdefault('_guicmd_groups', {}).setdefault(mid, [])      # [(ops count after the command, ops it recorded)]
    while grp and grp[-1][0] > len(e.ops): grp.pop()      # entries made stale by another undo path
    k = grp.pop()[1] if grp and grp[-1][0] == len(e.ops) else 1      # undo the WHOLE last command (one op per selected element), never a part of it
    for _ in range(min(k, len(e.ops))): e.undo()
    savemod.sync_edits(saves, mid, src)
    return k


def handle(saves, savemod, mid, src, body):
    """one command-bar edit line. Returns a JSON-able dict {ok, text, ...}; refusals are ok=False with the reason (never silent)."""
    line, eids = str(body.get('line', '')), body.get('eids') or []
    if not isinstance(eids, list) or not all(isinstance(e, int) and not isinstance(e, bool) for e in eids) or len(eids) > 5000: return {'ok': False, 'text': 'bad selection (ids must be integers, at most 5000 elements per command)'}
    eids = list(dict.fromkeys(eids))      # a repeated id would apply the same move twice
    try: verb, ops, text = parse(line, eids)
    except CmdError as e: return {'ok': False, 'text': str(e)}
    if not saves.available or not src: return {'ok': False, 'text': 'saving is not available for this model'}
    if verb in ('save', 'saveas'): return {'ok': True, 'verb': verb, 'client': verb, 'text': text}      # the browser clicks the real Save / Save as button (gate, backup, progress UI)
    if verb == 'pending':
        e = saves.edits(mid); return {'ok': True, 'verb': verb, 'n': len(e.ops), 'ops': e.ops, 'text': '%d pending edit(s)' % len(e.ops)}
    if verb == 'undo':
        e = saves.edits(mid)
        if not e.ops: return {'ok': False, 'text': 'no pending edit to undo'}
        undo_last(saves, savemod, mid, src); return {'ok': True, 'verb': verb, 'n': len(e.ops), 'text': 'removed the last pending edit (%d pending)' % len(e.ops)}
    info = saves.info(mid, src)
    if not info.get('open'): return {'ok': False, 'text': 'refused: this model cannot be edited (%s)' % (info.get('error') or 'unsupported Revit version; supported years are 2024, 2025 and 2026')}
    from . import edit as _ed
    if verb == 'set' and _ed.BACKEND() != 'rvtedit': return {'ok': False, 'text': 'refused: parameter edits need the rvtedit backend'}
    try: j = savemod.add_edits(saves, mid, src, [{k: v for k, v in o.items() if k not in ('fallback', 'intform')} for o in ops]); _group(saves, mid, j['n'], len(ops))
    except Exception as ex:
        if verb == 'set' and any('fallback' in o for o in ops):      # numeric-looking value on a parameter stored as text: record it as text instead
            if all(o.get('intform') for o in ops):      # whole number: the parameter may be stored as an Int (counts, choices) rather than a Double
                try: j = savemod.add_edits(saves, mid, src, [o['intform'] for o in ops]); _group(saves, mid, j['n'], len(ops))
                except Exception as exi: ex.int_reason = savemod.user_message(exi, savemod.error_status(exi)[0])
                else: return {'ok': True, 'verb': verb, 'n': j['n'], 'text': 'pending: %s (integer) on %d element(s) (%d pending)' % (text, len(ops), j['n'])}
            try: j = savemod.add_edits(saves, mid, src, [o.get('fallback', o) for o in ops]); _group(saves, mid, j['n'], len(ops))
            except Exception as ex2:
                st, code = savemod.error_status(ex2); return {'ok': False, 'code': code, 'text': 'refused: as a number: %s; as an integer: %s; as text: %s; nothing was recorded' % (savemod.user_message(ex, savemod.error_status(ex)[0])[:200], getattr(ex, 'int_reason', 'n/a (not a whole number)')[:200], savemod.user_message(ex2, st)[:200])}
            else: return {'ok': True, 'verb': verb, 'n': j['n'], 'text': 'pending: %s on %d element(s) (%d pending)' % (text, len(ops), j['n'])}
        st, code = savemod.error_status(ex); return {'ok': False, 'code': code, 'text': 'refused: ' + savemod.user_message(ex, st) + '; nothing was recorded'}
    return {'ok': True, 'verb': verb, 'n': j['n'], 'text': 'pending: %s on %d element(s) (%d pending). SAVE or SAVEAS writes it.' % (text, len(ops), j['n'])}
