"""Edit model for SAVE: a per-model list of ops replayed on the loaded bytes with the write-lab Editor (rvt-research/write-lab/wledit.py).
Ops: {'op': 'set_string', 'eid': int, 'field': 'ParamValueAString.m_value' (default), 'value': str, 'match': optional old text}.
The manifest handed to savegate declares exactly the edited elements ('el:<id>' keys), so verify fails if anything else changed."""
import os, sys, tempfile, struct

WL = os.path.expanduser(os.environ.get('RVTBALLET_WRITELAB', '~/rvt-research/write-lab'))
EL = os.path.expanduser(os.environ.get('RVTBALLET_EDITLAB', '~/rvt-research/edit-lab'))      # rvtedit.Edit (rvtedit2): same ops plus numeric params, dependents, delete, move
BACKEND = lambda: os.environ.get('RVTBALLET_EDIT_BACKEND', 'wledit')
DEFAULT_FIELD = 'ParamValueAString.m_value'
FIELDS = ('ParamValueAString.m_value', 'DatumPlane.m_text', 'DBView.m_viewName', 'SymbolInfo.m_name')   # string fields validated in write-lab (e3/e4)
LINKNAME_FIELD = 'RvtLinkInstance.m_name'      # opt-in only (RVTBALLET_ENABLE_LINKNAME=1), see validate_op
FAMNAME_FIELD = 'FamilyBase.m_name'      # c4x-opusyears 233/237: loadable family rename (+ its FamilySurrogate), opt-in only (RVTBALLET_ENABLE_FAMRENAME=1), see _check_family_rename


class EditError(Exception): pass


def _pid_for(name):
    """parameter id for a built-in parameter name via the reader's PNAMES table; ambiguous or unknown names raise"""
    rr = os.path.expanduser('~/rvt-research')
    if rr not in sys.path: sys.path.insert(0, rr)
    try: import rvt_params
    except ImportError as e: raise EditError('editing by parameter name needs the reader (rvt_params from ~/rvt-research): %s' % e)
    ids = [int(k) for k, v in rvt_params.PNAMES.items() if v == name]
    if not ids: raise EditError('unknown parameter name %r (not in the reader\'s built-in table)' % name)
    return ids          # several categories can share a name: the one stored on the element is chosen when the op is applied


STRING_READONLY = frozenset(['Construction Type Id', 'Analytic Construction'])      # c3x-opusjudge 297 (Revit 2026 VM, 2026 template panel type 5290: our write opened clean but the Revit-made twin refused 'twin parameter unusable Construction Type Id'; Analytic Construction is the library choice it derives from, unmeasured)
SCHEMA_NUM = frozenset(['Section Shape'])      # c3x-opusjudge 308: judge1 FAIL (3 untouched FamilySymbols differ, unexplained by the Revit twin)
ROUNDING_NUM = frozenset(['Structural Framing Length Roundoff', 'Rounding Overrides'])      # c3x-opusjudge 295: dependents re-rounded by Revit (judge1 FAIL 379 differ)
DERIVED_NUM = frozenset(['Unit weight'] + [a + ' ' + b for a in ('Young modulus', 'Poisson ratio', 'Shear modulus', 'Thermal expansion coefficient') for b in 'XYZ'])   # rvt_params.py: placeholder 0.0 on materials, Unit weight derived from Density on property sets (measured 2024/2026 e1_level: 23/23 such edits accepted then refused VerifyFailed)


PID_UNEXPOSED = frozenset((-1014001, -1014002, -1014003, -1014004))      # c3x-opusjudge 294: span direction symbol extents Top/Bottom/Left/Right. Revit 2026 census 244 shows them 'parameter missing' (CLASS_UNEXPOSED 'SpanDirectionSymbol'), but the reader classes the symbol as FamilyInstance (Autodesk Structural 2026 887760), so that class key never matched and set_num accepted all 4


def _canon_builtin_name(op):
    """set_num / set_string addressed by a built-in pid (negative id): every name-based guard (CLASS_UNEXPOSED, DERIVED_NUM, ranges, ...) keys on op['param'], so a pid
    without a name, or with another parameter's name, used to bypass them (c3x-opusjudge 294, Autodesk Structural 2026 BeamSystemTag 870669 Left/Right: refused by name,
    ACCEPTED by pid). The name is taken from the reader's table when absent, and a name that is not this pid's is refused. Unknown built-in ids keep their old handling."""
    pid = op.get('pid')
    if not isinstance(pid, int) or isinstance(pid, bool) or pid >= 0: return op
    if pid in PID_UNEXPOSED: raise EditError('parameter id %d is a span direction symbol extent: Revit does not show this stored value (Revit 2026 readback census), so the edit would be accepted yet have no effect; nothing was changed' % pid)
    rr = os.path.expanduser('~/rvt-research')
    if rr not in sys.path: sys.path.insert(0, rr)
    try: import rvt_params
    except ImportError as e: raise EditError('editing by parameter id needs the reader (rvt_params from ~/rvt-research) to name the parameter: %s' % e)
    nm = rvt_params.PNAMES.get(pid, rvt_params.PNAMES.get(str(pid)))
    if nm is None: return op
    if op.get('param') is None: return dict(op, param=nm)
    if op['param'] != nm: raise EditError('parameter id %d is %r, not %r: the name and the id disagree, so it is unclear which parameter is meant; nothing was changed' % (pid, nm, op['param']))
    return op


def _param_spec(op):
    """(pid, candidate pids) of a parameter addressed by id or by NAME (resolved against the element when the op is applied)"""
    pid = op.get('pid')
    if pid is None: return None, _pid_for(op.get('param') or '')
    if not isinstance(pid, int) or isinstance(pid, bool): raise EditError('pid must be an integer')
    return pid, None


_BAD_CTRL = frozenset(map(chr, list(range(1, 9)) + [11, 12] + list(range(14, 32)) + [0x7f, 0x2028, 0x2029, 0xfffe, 0xffff] + list(range(0xfdd0, 0xfdf0))))


def _check_text(v):
    """NUL / length, and no characters beyond the BMP: a surrogate pair in a by-name string parameter was written without error and the gate accepted the output, but the element's parameter list then reads back truncated
    (13 of 26 parameters, edited one unreadable; c3x-rvtmatrix 2026-10-30, 2024 Construction template, rvtedit backend). Refused until the writer encoding is proven."""
    if '\0' in v or len(v) > 4096: raise EditError('value must not contain NUL and must be at most 4096 characters')
    if any(ch in _BAD_CTRL for ch in v): raise EditError('control characters (other than tab, line feed, carriage return), U+2028/U+2029 and Unicode noncharacters (U+FDD0..FDEF, U+FFFE/U+FFFF) are not supported in values: no Revit oracle verdict yet; nothing was changed')
    if any(0xD800 <= ord(ch) <= 0xDFFF for ch in v): raise EditError('unpaired surrogate characters cannot be encoded; nothing was changed')
    if any(ord(ch) > 0xFFFF for ch in v): raise EditError('characters outside the Basic Multilingual Plane (emoji, rare CJK) are not supported in values yet; nothing was changed')


_OP_KEYS = {'set_text': {'op', 'eid', 'value'}, 'set_string': {'op', 'eid', 'param', 'value', 'match', 'field', 'pid', 'pids', 'kind', 'expect'}, 'move': {'op', 'eid', 'dx', 'dy', 'dz'}, 'set_num': {'op', 'eid', 'param', 'pid', 'pids', 'value', 'kind'}, 'delete': {'op', 'eid'}, 'rotate': {'op', 'eid', 'deg'}, 'change_type': {'op', 'eid', 'type_eid'}, 'set_type_num': {'op', 'eid', 'param', 'pid', 'value'}, 'set_type_eid': {'op', 'eid', 'pid', 'target'}, 'set_type_yesno': {'op', 'eid', 'pid', 'value'}, 'set_type_material': {'op', 'eid', 'target'}, 'set_link_path': {'op', 'eid', 'value'}, 'set_link_load': {'op', 'eid', 'value'}, 'set_link_override': {'op', 'eid', 'link', 'linked_view'}, 'set_room_bounding': {'op', 'eid', 'value'}}      # strict key sets only for ops whose optional keys are safety guards


# VM-measured (c6x-rvtwrite, 2024 and 2025 Snowdon HVAC): writing the stored ParamValueInt of these does not change what the Revit API reports
# Int parameters that are choice lists: allowed range (inclusive), VM-measured with the Revit API display name (blank = invalid): Detail Level 1..3 valid, 4 blank (0 not measured, refused);
# Mullion Family General Shape 0..5 valid (6 blank); Tangent Joins 0 and 2 valid, 3 blank (1 assumed valid between them)
_SIZE_WORDS = ('width', 'thickness', 'length', 'depth', 'radius', 'diameter', 'spacing', 'size', 'height')
_SIGNED_WORDS = ('offset', 'elevation', 'extension', 'rotation', 'angle', 'slope', 'shift', 'cutback', 'justification', 'position')


def _size_param(name):
    """True when a parameter caption names a size that Revit keeps non-negative (Width, Thickness, Length, ...); offsets/elevations/angles may be negative"""
    n = str(name or '').lower()
    return any(w in n for w in _SIZE_WORDS) and not any(w in n for w in _SIGNED_WORDS)


ENUM_INT_RANGE = {'Detail Level': (1, 3), 'Mullion Family General Shape': (0, 5), 'Tangent Joins': (0, 2)}
DOUBLE_RANGE = {'Width Factor': (0.1, 10.0)}      # c3x-opusjudge 237 (Revit 2026 VM, judge1 strict twin, Structural sample TextNoteType 388): Revit's own Set accepts 0.1, 0.5, 1.5, 3, 10 and refuses 0, 0.001, 0.0099, 0.01, 0.0999, 10.01, 50, 100, 100.01, 1000, 1e5; the writer had saved 0 / 0.001 / 1000 / 1e5 (open clean, value Revit cannot make)


def _discipline_ok(v):
    """Discipline is a bit-flag choice: values seen in the Autodesk samples are 1, 2, 4, 8, 16 and 4095; Revit 2024 and 2026 show 3 and 5 with a blank name (VM readback), i.e. not a valid choice"""
    return v == 4095 or (v > 0 and v & (v - 1) == 0)


# material Class / Behavior: the reader shows the material asset's value, the stored ParamValueInt is a different field, so the edit never reads back (save-time read-back refuses it with 422 'unchanged by the edit'); refuse at /edit instead
READBACK_NEVER_MATCHES_INT = {'Class', 'Behavior'}
REVIT_IGNORES_STORED_INT = {'Return Airflow', 'Power Load Units', 'Lighting Load Units'}
_WL3 = {'Witness Line Extension', 'Witness Line Gap to Element', 'Witness Line Length'}; _SPOT_HIDDEN = _WL3 | {'Center Mark Size', 'Dimension Line Extension', 'Flipped Dimension Line Extension', 'Text Offset'}
DIMSTYLE_UNEXPOSED = {0: {'Center Mark Size'}, 1: {'Center Mark Size'}, 2: _WL3, 9: _WL3, 4: _SPOT_HIDDEN, 5: _SPOT_HIDDEN, 8: _SPOT_HIDDEN}      # c3x-opusjudge 243 (Revit 2026 VM judge1 readback census, Autodesk Structural 2026, one style per m_dimensionStyleType: 0 linear 578740, 1 angular 578664, 2 radial 19034, 9 diameter 247166, 4/5/8 spot 11807/68707/155083): stored Doubles Revit reports 'parameter missing' for on that style kind; a write there is accepted yet has no visible effect. Style kinds not in this table: only DIMSTYLE_UNMEASURED_OK is written
DIMSTYLE_UNMEASURED_OK = {'Width Factor'}
_MAT_STRUCT_HIDDEN = {'Bending', 'Shear perpendicular to grain', 'Shear parallel to grain', 'Compression perpendicular to grain', 'Compression parallel to grain', 'Resistance calculation strength', 'Reduction factor for shear', 'Minimum tensile strength', 'Minimum yield stress', 'Shear strength modification', 'Shear reinforcement yield stress', 'Bending reinforcement', 'Concrete compression', 'Lightweight'}
STRING_CLASS_UNEXPOSED = {'PropertySetLibrary': None, 'MaterialElem': {'Subclass', 'Grade', 'Species'}, 'ZoneElement': {'Name'}}      # ZoneElement: c3x-opusjudge 248 (Autodesk HVAC 2026, the only zone = Revit's default zone 378251 stores Name '0', Revit shows 'Default'; no user zone measured, so zone renames stay refused)
# STRING_CLASS_UNEXPOSED source: c3x-opusjudge 247 (Revit 2026 judge1 readback census of 177 stored strings, one element per class, Autodesk Structural 2026): PropertySetLibrary 142/142 and material Subclass/Grade/Species are 'parameter missing' in Revit; set_string accepted them with no visible effect. None = every parameter of the class
STRING_NAME_DERIVED = {'Assembly Description'}      # read-only in Revit (from the Assembly Code table): StairsType 253391 stores 'Stair Construction', Revit shows ''
_ROOM_COMPUTED = {'Sensible Heat Gain per person', 'Latent Heat Gain per person', 'Total Heat Gain per person', 'Area per Person', 'Specified Lighting Load', 'Specified Power Load'}      # c3x-opusjudge 245 (Revit 2026 readback, Autodesk HVAC 2026 room 1410856, occupancy 'By Space Type'): stored 0 shown 250/200/450 Btu and 308 SF from the space type; stored 161/209 shown 0 W
NUM_CLASS_UNMEASURED = ('CopyWatchProperties',)      # c3x-opusjudge 282 (Autodesk HVAC 2024, element 1363939: set_num accepted for all 4 stored Doubles -1016006 'Offset Level', -1016012/13/14; no census file held this class, so Revit exposure is unmeasured; RVTBALLET_NUM_UNMEASURED=1 for research)
CLASS_UNEXPOSED = {'PropertySetLibrary': None, 'MaterialElem': _MAT_STRUCT_HIDDEN, 'SpanDirectionSymbol': {'Left', 'Right', 'Top', 'Bottom'}, 'BeamSystemTag': {'Left', 'Right'}, 'SpotElevation': {'Leader'}, 'LeaderStyle': {'Heavy End Pen Weight'}, 'RoomElem': _ROOM_COMPUTED, 'PropertySetElement': {'Shear perpendicular to grain'}}      # PropertySetElement: c3x-opusjudge 250 (Revit 2023 readback, rst_basic 2023 Generic asset 174475: 'parameter missing' while every other stored asset value is shown)      # c3x-opusjudge 244 (Revit 2026 VM judge1 readback census of 1017 stored built-in values, first element of each of 289 classes, Autodesk Structural 2026): stored values Revit does not show on that class ('parameter missing': PropertySetLibrary 839/839, material structural leftovers 13 names that PropertySetElement does show; tag/symbol extents) or shows from another field (SpotElevation Leader stored 1 shown No; LeaderStyle Heavy End Pen Weight stored 1 shown 7). None = every parameter of the class. A write there is accepted yet has no visible effect


def validate_op(op):
    if not isinstance(op, dict) or op.get('op') not in ('set_text', 'set_string', 'set_num', 'delete', 'move', 'rotate', 'change_type', 'set_link_override', 'set_type_num', 'set_type_eid', 'set_type_yesno', 'set_type_material', 'set_link_path', 'set_link_load', 'set_room_bounding'): raise EditError('unsupported edit op (supported: set_string, set_num, delete, move, rotate)')
    if not isinstance(op.get('eid'), int) or isinstance(op.get('eid'), bool): raise EditError('eid (element id) must be an integer')
    _ok = _OP_KEYS.get(op['op'])
    if _ok is not None and set(op) - _ok: raise EditError('unknown key(s) %s for %s (a misspelt guard such as match would be silently dropped): nothing was changed' % (sorted(set(op) - _ok), op['op']))
    if not 0 <= op['eid'] < 2 ** 63: raise EditError('eid (element id) is out of range')
    if op['op'] in ('set_num', 'set_string'): op = _canon_builtin_name(op)
    if op['op'] == 'move':
        if BACKEND() != 'rvtedit': raise EditError('move needs the rvtedit backend (RVTBALLET_EDIT_BACKEND=rvtedit)')
        d = [op.get(k, 0.0) for k in ('dx', 'dy', 'dz')]
        if any(isinstance(v, bool) or not isinstance(v, (int, float)) or v != v or abs(v) > 1e4 for v in d): raise EditError('dx, dy, dz must be finite numbers (Revit internal units = feet), |v| <= 10000 (VM probe: a +45000 ft move made Revit 2024 raise a far-from-origin dialog on open)')
        if not any(d): raise EditError('move by zero')
        if max(abs(v) for v in d) < 1e-6: raise EditError('move of %.3g ft is below the 1e-6 ft witness resolution (compose drops moves under 1e-12 ft; the gate tolerance is 1e-6 ft, so a smaller move could not be told from no move): refused rather than reported as moved while the file stays unchanged' % max(abs(v) for v in d))
        return {'op': 'move', 'eid': op['eid'], 'dx': float(d[0]), 'dy': float(d[1]), 'dz': float(d[2])}
    if op['op'] == 'change_type':
        if os.environ.get('RVTBALLET_ENABLE_CHANGETYPE') != '1': raise EditError('change_type is disabled (opt-in: RVTBALLET_ENABLE_CHANGETYPE=1; no Revit evidence for it yet)')
        if BACKEND() != 'rvtedit': raise EditError('change_type needs the rvtedit backend (RVTBALLET_EDIT_BACKEND=rvtedit)')
        t = op.get('type_eid')
        if not isinstance(t, int) or isinstance(t, bool) or not 0 <= t < 2 ** 63: raise EditError('type_eid (the FamilySymbol element id) must be an integer')
        return {'op': 'change_type', 'eid': op['eid'], 'type_eid': t}
    if op['op'] == 'set_type_num':
        if os.environ.get('RVTBALLET_ENABLE_TYPEPARAM') != '1': raise EditError('set_type_num is disabled (opt-in: RVTBALLET_ENABLE_TYPEPARAM=1; no Revit evidence for it yet)')
        if BACKEND() != 'rvtedit': raise EditError('set_type_num needs the rvtedit backend (RVTBALLET_EDIT_BACKEND=rvtedit)')
        v = op.get('value'); nm = op.get('param'); pid = op.get('pid')
        if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v or abs(v) > 1e15: raise EditError('value must be a finite number (Revit internal units, feet for lengths)')
        if abs(v) > 1e6 or (v != 0 and abs(v) < 1e-12): raise EditError('value %r is outside the range the writer accepts for a type parameter (|v| <= 1e6, no subnormals); Revit behaviour for such values is unverified' % (v,))
        if v < 0: raise EditError('negative type parameter value %r refused: the Revit VM accepted -5 on a width without an error but its stored result was not verified (it may clamp or reject); nothing was changed' % (v,))
        if (nm is None) == (pid is None): raise EditError('give exactly one of param (the type parameter caption) or pid (its parameter element id)')
        if pid is not None and (not isinstance(pid, int) or isinstance(pid, bool) or pid <= 0): raise EditError('pid must be a positive integer (family parameter element id)')
        if nm is not None and (not isinstance(nm, str) or not nm): raise EditError('param must be a caption string')
        return {'op': 'set_type_num', 'eid': op['eid'], 'pid': pid, 'param': nm, 'value': float(v)}
    if op['op'] == 'set_text':
        if os.environ.get('RVTBALLET_ENABLE_TEXTCONTENT') != '1': raise EditError('set_text is disabled (opt-in: RVTBALLET_ENABLE_TEXTCONTENT=1; the product op has no Revit open verdict yet, only the lab prototype)')
        if BACKEND() != 'rvtedit': raise EditError('set_text needs the rvtedit backend (RVTBALLET_EDIT_BACKEND=rvtedit)')
        t = op.get('value')
        if not isinstance(t, str) or not t.strip(): raise EditError('value must be a non-empty text (an empty text note is deleted or rejected by Revit)')
        if len(t) > 4096: raise EditError('text note text must be at most 4096 characters (the VM-verified range is up to 4004; longer values are not verified, nothing was changed)')
        if any(ord(c) < 32 for c in t): raise EditError('control characters/newlines in text note text are not supported (a bare LF is dropped by RTF, silently merging lines)')
        try: t.encode('cp1252')
        except UnicodeEncodeError: raise EditError('text has characters outside cp1252: only the ANSI RTF form is verified, nothing was changed')
        return {'op': 'set_text', 'eid': op['eid'], 'value': t}
    if op['op'] == 'set_room_bounding':
        if os.environ.get('RVTBALLET_ENABLE_ROOMBOUND') != '1': raise EditError('set_room_bounding is disabled (opt-in: RVTBALLET_ENABLE_ROOMBOUND=1; no Revit open verdict yet)')
        if BACKEND() != 'rvtedit': raise EditError('set_room_bounding needs the rvtedit backend (RVTBALLET_EDIT_BACKEND=rvtedit)')
        if not isinstance(op.get('value'), bool): raise EditError('value must be true or false')
        return {'op': 'set_room_bounding', 'eid': op['eid'], 'value': op['value']}
    if op['op'] == 'set_type_eid':
        if os.environ.get('RVTBALLET_ENABLE_TYPEEID') != '1': raise EditError('set_type_eid is disabled (opt-in: RVTBALLET_ENABLE_TYPEEID=1; no Revit evidence for it yet)')
        if BACKEND() != 'rvtedit': raise EditError('set_type_eid needs the rvtedit backend (RVTBALLET_EDIT_BACKEND=rvtedit)')
        pid, tgt = op.get('pid'), op.get('target')
        if not isinstance(pid, int) or isinstance(pid, bool) or pid <= 0: raise EditError('pid must be a positive integer (family parameter element id)')
        if not isinstance(tgt, int) or isinstance(tgt, bool) or tgt <= 0: raise EditError('target must be a positive element id')
        return {'op': 'set_type_eid', 'eid': op['eid'], 'pid': pid, 'target': tgt}
    if op['op'] == 'set_type_yesno':
        if os.environ.get('RVTBALLET_ENABLE_TYPEYESNO') != '1': raise EditError('set_type_yesno is disabled (opt-in: RVTBALLET_ENABLE_TYPEYESNO=1; Revit-verified only for one parameter on one 2024 file)')
        if BACKEND() != 'rvtedit': raise EditError('set_type_yesno needs the rvtedit backend (RVTBALLET_EDIT_BACKEND=rvtedit)')
        if op.get('pid') != -1019013 or isinstance(op.get('pid'), bool): raise EditError('only the built-in parameter Export Type to IFC (pid -1019013) is Revit-witnessed for Yes/No create')
        v = op.get('value')
        if isinstance(v, bool): v = int(v)
        if isinstance(v, float) or v not in (0, 1): raise EditError('value must be true/false or 0/1')
        return {'op': 'set_type_yesno', 'eid': op['eid'], 'pid': -1019013, 'value': v}
    if op['op'] == 'set_type_material':
        if os.environ.get('RVTBALLET_ENABLE_TYPEEID') != '1': raise EditError('set_type_material is disabled (opt-in: RVTBALLET_ENABLE_TYPEEID=1; no Revit open verdict yet)')
        if BACKEND() != 'rvtedit': raise EditError('set_type_material needs the rvtedit backend (RVTBALLET_EDIT_BACKEND=rvtedit)')
        tgt = op.get('target')
        if not isinstance(tgt, int) or isinstance(tgt, bool) or tgt <= 0: raise EditError('target must be a positive material element id')
        return {'op': 'set_type_material', 'eid': op['eid'], 'target': tgt}
    if op['op'] == 'rotate':
        if BACKEND() != 'rvtedit': raise EditError('rotate needs the rvtedit backend (RVTBALLET_EDIT_BACKEND=rvtedit)')
        d = op.get('deg')
        if isinstance(d, bool) or not isinstance(d, (int, float)) or d != d or abs(d) > 360: raise EditError('deg must be a finite number of degrees, |deg| <= 360')
        if d % 360 == 0: raise EditError('rotate by a multiple of 360 degrees changes nothing')
        if min(d % 360, 360 - d % 360) < 1e-6: raise EditError('rotate by %.3g degrees (mod 360) is below the 1e-6 degree resolution: smaller angles can leave the stored transform unchanged (accepted as a silent no-op) or be undetectable by the readback witness' % d)
        return {'op': 'rotate', 'eid': op['eid'], 'deg': float(d)}
    if op['op'] == 'set_link_override':
        if os.environ.get('RVTBALLET_ENABLE_LINKOVERRIDE') != '1': raise EditError('link override edit is disabled (opt-in: RVTBALLET_ENABLE_LINKOVERRIDE=1; Revit-verified on 2024 only)')
        if BACKEND() != 'rvtedit': raise EditError('link override edit needs the rvtedit backend (RVTBALLET_EDIT_BACKEND=rvtedit)')
        for k in ('link', 'linked_view'):
            if not isinstance(op.get(k), int) or isinstance(op.get(k), bool) or op[k] <= 0: raise EditError('%s must be a positive element id' % k)
        return {'op': 'set_link_override', 'eid': op['eid'], 'link': op['link'], 'linked_view': op['linked_view']}
    if op['op'] == 'set_link_load':
        if os.environ.get('RVTBALLET_ENABLE_LINKLOAD') != '1': raise EditError('link load-state edit is disabled (opt-in: RVTBALLET_ENABLE_LINKLOAD=1; Revit-verified on 2024, 2025 and 2026)')
        if BACKEND() != 'rvtedit': raise EditError('link load-state edit needs the rvtedit backend (RVTBALLET_EDIT_BACKEND=rvtedit)')
        if not isinstance(op.get('value'), bool): raise EditError('value must be true (load) or false (unload)')
        return {'op': 'set_link_load', 'eid': op['eid'], 'value': op['value']}
    if op['op'] == 'set_link_path':
        if os.environ.get('RVTBALLET_ENABLE_LINKPATH') != '1': raise EditError('link path edit is disabled (opt-in: RVTBALLET_ENABLE_LINKPATH=1; Revit-verified on 2024 only)')
        if BACKEND() != 'rvtedit': raise EditError('link path edit needs the rvtedit backend (RVTBALLET_EDIT_BACKEND=rvtedit)')
        v = op.get('value')
        if not isinstance(v, str) or not v.strip() or len(v) > 32000 or any(ord(c) < 32 for c in v): raise EditError('link path must be a non-empty string without control characters, at most 32000 chars')
        _check_text(v)
        import unicodedata      # c1x-rvtlink: characters no Windows path can hold, and invisible/format characters (bidi override, zero-width, BOM, noncharacters): refuse instead of storing a path Revit may not round-trip
        if any(c in '<>"|?*' or ord(c) in range(127, 160) or unicodedata.category(c) in ('Cf', 'Cn', 'Co') for c in v) or v != v.rstrip(' .'): raise EditError('link path holds a character Windows paths cannot contain (<>"|?*), an invisible/format/control character, or ends in a space or dot')
        return {'op': 'set_link_path', 'eid': op['eid'], 'value': v}
    if op['op'] == 'delete':
        if os.environ.get('RVTBALLET_ENABLE_DELETE') != '1': raise EditError('delete is disabled (opt-in: RVTBALLET_ENABLE_DELETE=1; no Revit evidence for it yet)')
        if BACKEND() != 'rvtedit': raise EditError('delete needs the rvtedit backend (RVTBALLET_EDIT_BACKEND=rvtedit)')
        return {'op': 'delete', 'eid': op['eid']}
    if op['op'] == 'set_num':
        kind = op.get('kind', 'Double')
        if kind not in ('Double', 'Int'): raise EditError('kind must be Double or Int')
        v = op.get('value')
        if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v or abs(v) > 1e15: raise EditError('value must be a finite number')
        if kind == 'Int' and (not isinstance(v, int) or abs(v) >= 2 ** 31): raise EditError('Int value must be a 32-bit integer')
        if v < 0 and _size_param(op.get('param')): raise EditError('negative value %r for %r refused: a size (width, thickness, length, depth, radius, ...) cannot be negative in Revit, and the writer would store it unchecked (c5x-opusyears: set_num saved Width on side 2 = -5 on 2022 and on the 2024 CLI default path); nothing was changed' % (v, op.get('param')))
        if v < 0 and kind == 'Double' and not op.get('param'): raise EditError('negative value %r addressed by property id only (no caption): the writer cannot tell a size (never negative in Revit) from an offset, so it is refused; pass the parameter caption (offsets, elevations and angles may be negative); nothing was changed' % (v,))      # c2x-rvtdiff 2026-12-03: pid-only path skipped the size check
        if v == 0 and kind == 'Double' and _size_param(op.get('param')): raise EditError('zero value for %r refused: a size (width, thickness, length, ...) of 0 is below the minimum length Revit accepts (it refuses even 0.0099 for a Width Factor), and the writer would store it unchecked; nothing was changed' % (op.get('param'),))      # c2x-rvtdiff 2026-12-03 item 98: fail closed, no Revit twin for zero yet
        if kind == 'Double' and op.get('param') in DOUBLE_RANGE and not DOUBLE_RANGE[op['param']][0] <= v <= DOUBLE_RANGE[op['param']][1]: raise EditError('%s %r is outside the range Revit accepts (%g to %g; Revit refuses to set it itself, measured in Revit 2026). Nothing was changed.' % (op['param'], v, DOUBLE_RANGE[op['param']][0], DOUBLE_RANGE[op['param']][1]))
        if op.get('param') in SCHEMA_NUM: raise EditError('parameter %r selects the structural section schema of a family: Revit adds or rebuilds the section parameters of every type of the family when it changes (Revit 2024 VM, Autodesk 2024 template family 113465 Section Shape 0 -> 1: 3 types gain Centroid / Moment of Inertia / ... parameters, and Revit\'s own edit differs from a bare write on the family and on those types), so a bare write is not what Revit does; nothing was changed. Change it in Revit.' % op.get('param'))      # c3x-opusjudge 308
        if op.get('param') in ROUNDING_NUM: raise EditError('parameter %r is a rounding setting: Revit re-rounds every dependent length when it changes (Revit 2026 VM, Autodesk Structural 2026 family 937123: 379 untouched framing elements differ after the bare write, 227 of them the same dependents a Revit-made edit changes), so a bare write leaves those values stale; nothing was changed. Edit it in Revit.' % op.get('param'))      # c3x-opusjudge 295
        if op.get('param') in DERIVED_NUM: raise EditError('parameter %r is a structural-asset value that this reader shows as a derived or placeholder value (not the stored field), so an edit cannot be verified; nothing was changed. Edit it in Revit.' % op.get('param'))
        if kind == 'Int' and op.get('param') in ENUM_INT_RANGE and not ENUM_INT_RANGE[op['param']][0] <= v <= ENUM_INT_RANGE[op['param']][1]: raise EditError('%s %d is not a valid choice (Revit would show it with a blank name); valid values are %d to %d. Nothing was changed.' % (op['param'], v, ENUM_INT_RANGE[op['param']][0], ENUM_INT_RANGE[op['param']][1]))
        if kind == 'Int' and op.get('param') == 'Discipline' and not _discipline_ok(v): raise EditError('Discipline %d is not a valid choice (Revit would show it with a blank name); valid values are 1, 2, 4, 8, 16 and 4095. Nothing was changed.' % v)
        if kind == 'Int' and op.get('param') in READBACK_NEVER_MATCHES_INT: raise EditError('parameter %r: the value shown for it comes from the material asset, not from the stored integer, so an edit cannot be verified; nothing was changed. Edit it in Revit.' % op['param'])
        if op.get('param') in ('Italic', 'Bold', 'Underline'): raise EditError('parameter %r (style flag; element 0 is the document-level style holder): the stored value can be changed, but Revit (VM API readback: element 0 of a 2024 family, DimensionStyle and SpotElevationStyle of HVAC 2026) still shows the old value, so the edit would be accepted yet have no effect (also when stored as a Double: Structural 2026 DimensionType 19034 Bold Double 1.0 / 0.5 read back as Integer 0, c3x-opusjudge 242); nothing was changed' % op.get('param'))      # c5x-fam2020 item 28
        if op.get('param') in REVIT_IGNORES_STORED_INT: raise EditError('parameter %r: the stored integer can be changed, but the real Revit (2024 and 2026 VM readback) still shows the old value for it, so the edit would have no effect there; nothing was changed. Edit it in Revit.' % op.get('param'))
        pid, cands = _param_spec(op)
        if BACKEND() != 'rvtedit': raise EditError('set_num needs the rvtedit backend (RVTBALLET_EDIT_BACKEND=rvtedit)')
        return {'op': 'set_num', 'eid': op['eid'], 'pid': pid, 'pids': cands, 'param': op.get('param'), 'value': float(v) if kind == 'Double' else int(v), 'kind': kind}
    if not isinstance(op.get('value'), str): raise EditError('value must be a string')
    if op.get('param') is not None or op.get('pid') is not None:       # address the parameter by NAME/ID instead of by old text (several string parameters can hold the same text)
        if BACKEND() != 'rvtedit': raise EditError('editing a parameter by name or id needs the rvtedit backend (RVTBALLET_EDIT_BACKEND=rvtedit)')
        pid, cands = _param_spec(op)
        _check_text(op['value'])
        return {'op': 'set_string', 'eid': op['eid'], 'field': 'ParamValueAString.m_value', 'value': op['value'], 'match': None, 'pid': pid, 'pids': cands, 'param': op.get('param'), 'kind': 'AString', 'expect': op.get('match')}
    _check_text(op['value'])
    f = op.get('field') or DEFAULT_FIELD
    if f == LINKNAME_FIELD and os.environ.get('RVTBALLET_ENABLE_LINKNAME') == '1':      # c7x-opusyears 2026-11-23: Revit link instance Name, opt-in research (VM PASS 1 file: Revit 2022 rst_basic, j54); not in FIELDS so no year gets it by default
        if BACKEND() != 'rvtedit': raise EditError('renaming a link instance needs the rvtedit backend (RVTBALLET_EDIT_BACKEND=rvtedit)')
    elif f == FAMNAME_FIELD and os.environ.get('RVTBALLET_ENABLE_FAMRENAME') == '1':      # c4x-opusyears 237: research twin VM PASS (2025 template) + mirror check identical to Revit's twin; opt-in until the product output is judged on more years
        if BACKEND() != 'rvtedit': raise EditError('renaming a family needs the rvtedit backend (RVTBALLET_EDIT_BACKEND=rvtedit)')
    elif f not in FIELDS: raise EditError('field %r is not writable (writable: %s)' % (f, ', '.join(FIELDS)))
    m = op.get('match')
    if m is not None and not isinstance(m, str): raise EditError('match must be a string')
    return {'op': 'set_string', 'eid': op['eid'], 'field': f, 'value': op['value'], 'match': m}


class Edits:
    def __init__(self): self.ops = []
    def add(self, op): self.ops.append(validate_op(op)); return len(self.ops)
    def undo(self):
        if not self.ops: raise EditError('nothing to undo')
        return self.ops.pop()
    def manifest(self, deleted=None):
        gone = {'el:%d' % i for i in (deleted or [])}
        m = {'modified': sorted({'el:%d' % o['eid'] for o in compose(self.ops) if o['op'] != 'delete'} - gone)}
        if gone: m['deleted'] = sorted(gone)
        asked = {'el:%d' % o['eid'] for o in compose(self.ops) if o['op'] == 'delete'}
        if asked: m['must_delete'] = sorted(asked)      # savegate: the elements the caller explicitly asked to delete must really be gone from the output (a delete that silently did nothing is refused)
        return m


def compose(ops):
    """the ops of one save with repeated edits of the same thing merged (QUEUE 83: the record editor diffs every op against the ORIGINAL record, so two string edits of one parameter overlapped and corrupted the
    record, and move +2 then move -2 overlaid to -2 instead of 0). Rules: by-name/id parameter edits: the last one per (element, parameter, kind) wins; moves of one element add up; rotations of one element add up
    (a rotation about the instance's own origin commutes with a translation); a net zero move / rotation is dropped (the element is unchanged, so it is not declared either); every other op on a deleted element is dropped.
    Ops without a parameter name/id (text-match edits) are kept as they are, in order."""
    import math
    dels = {o['eid'] for o in ops if o['op'] == 'delete'}; seen_del = set(); out = []; slot = {}
    for o in ops:
        e = o['eid']; k = None
        if o['op'] == 'delete':
            if e in seen_del: continue
            seen_del.add(e); out.append(o); continue
        if e in dels: continue
        if o['op'] in ('set_string', 'set_num') and (o.get('param') is not None or o.get('pid') is not None): k = (o['op'], e, o.get('kind'), o.get('pid'), o.get('param'))
        elif o['op'] == 'move': k = ('move', e)
        elif o['op'] == 'rotate': k = ('rotate', e)
        elif o['op'] == 'set_type_num': k = ('set_type_num', e, o.get('pid'), o.get('param'))
        elif o['op'] == 'set_type_eid': k = ('set_type_eid', e, o.get('pid'))
        elif o['op'] == 'set_type_yesno': k = ('set_type_yesno', e, o.get('pid'))
        elif o['op'] == 'set_text': k = ('set_text', e)      # the last text wins
        elif o['op'] == 'set_room_bounding': k = ('set_room_bounding', e)      # the last value wins
        elif o['op'] == 'set_type_material': k = ('set_type_material', e)
        elif o['op'] == 'change_type': k = ('change_type', e)      # the last type wins
        elif o['op'] == 'set_link_load': k = ('set_link_load', e)      # the last value wins
        elif o['op'] == 'set_link_path': k = ('set_link_path', e)      # the last path wins
        elif o['op'] == 'set_link_override': k = ('set_link_override', e, o['link'])      # the last setting wins
        if k is None: out.append(o); continue
        if k in slot:
            i = slot[k]
            if o['op'] == 'move': out[i] = dict(out[i], dx=out[i]['dx'] + o['dx'], dy=out[i]['dy'] + o['dy'], dz=out[i]['dz'] + o['dz'])
            elif o['op'] == 'rotate': out[i] = dict(out[i], deg=out[i]['deg'] + o['deg'])
            else: out[i] = o
        else: slot[k] = len(out); out.append(dict(o))
    keep = []
    for o in out:
        if o['op'] == 'move' and max(abs(o['dx']), abs(o['dy']), abs(o['dz'])) > 1e4: raise EditError('the moves of element %d add up beyond 10000 ft; nothing was changed' % o['eid'])
        if o['op'] == 'move' and max(abs(o['dx']), abs(o['dy']), abs(o['dz'])) < 1e-12: continue
        if o['op'] == 'rotate' and abs(math.remainder(o['deg'], 360.0)) < 1e-9: continue
        keep.append(o)
    return keep


def apply(buf, ops): return apply_full(buf, ops)[0]


_DIRTY = __import__('threading').local()      # per thread: {partition stream: set(member idx)} the writer rewrote during the last apply_full (None = could not be determined)


def last_dirty_members():
    """{stream: [member index]} the writer changed, in OUTPUT indexing: members dropped by _drop_empty_members are removed and later indices shifted"""
    d = getattr(_DIRTY, 'd', None)
    if d is None: return None
    out = {}
    for k, v in d.items():
        dr = DROPPED_MEMBERS.get(k, ())
        out[k] = sorted(i - sum(1 for x in dr if x < i) for i in v if i not in dr)
    return out


def member_diff_ranges(src, out, dm):
    """{stream: {str(member): [[lo, hi), ...]}} the exact byte runs the writer changed inside each declared dirty member (equal-length members only; a length change gets no entry). The gate (manifest member_diff_ranges) then refuses any byte that differs outside them: a flip next to the edit, inside the span window but outside the writer's own runs, was ACCEPTED (c2x-rvtsave 2026-11-12)."""
    import cfb, rvtw, wlpart
    a, b = cfb.CFB(src).streams(), cfb.CFB(out).streams(); res = {}
    for pn, mem in (dm or {}).items():
        pa, pb = wlpart.Partition(rvtw.Stream(a[pn].data)), wlpart.Partition(rvtw.Stream(b[pn].data))
        for mi in mem:
            ra, rb = bytes(pa.mem[mi]['raw']), bytes(pb.mem[mi]['raw'])
            if len(ra) != len(rb): continue
            runs = []; i = 0; n = len(ra)
            while i < n:
                if ra[i] != rb[i]:
                    j = i
                    while j < n and ra[j] != rb[j]: j += 1
                    runs.append([i, j]); i = j
                else: i += 1
            res.setdefault(pn, {})[str(mi)] = runs
    return res


def member_raw_digests(out, dm):
    """{stream: {str(member): sha256 hex of the decompressed member}} of the writer's own output, for every declared dirty member. The gate (manifest member_raw_sha256) requires the output member to equal it exactly: member_diff_ranges only bounds WHERE bytes differ, a flip of a byte the writer itself changed (rotate: 2 of 6 window flips, c2x-rvtsave 2026-11-12) passed it."""
    import cfb, rvtw, wlpart, hashlib
    b = cfb.CFB(out).streams(); res = {}
    for pn, mem in (dm or {}).items():
        pb = wlpart.Partition(rvtw.Stream(b[pn].data))
        for mi in mem: res.setdefault(pn, {})[str(mi)] = hashlib.sha256(bytes(pb.mem[mi]['raw'])).hexdigest()
    return res


def _sweep_stale_edit_dirs(max_age=6 * 3600):
    """a SIGKILL/power loss in the middle of an edit leaves rvtballet-edit-* (a full copy of the user's model) in the temp dir; remove our own such dirs older than max_age (an edit takes minutes)"""
    import time, shutil
    td = tempfile.gettempdir(); now = time.time()
    try: names = os.listdir(td)
    except OSError: return 0
    n = 0
    for nm in names:
        if not nm.startswith('rvtballet-edit-'): continue
        p = os.path.join(td, nm)
        try:
            st = os.lstat(p)
            if os.path.isdir(p) and not os.path.islink(p) and st.st_uid == os.getuid() and now - st.st_mtime > max_age: shutil.rmtree(p, ignore_errors=True); n += 1
        except OSError: pass
    return n


ASM_MOVED = []      # (member eid, dx, dy, dz) of every nested-assembly member the lab writer moved besides the op's own element (c4x-rvtdiff 144): the save path declares them as moves so the gate checks each one
VP_UNPLACED = []      # c6x-opusyears: views whose Viewport was deleted in this apply; the save path declares ONLY their derived sheet readouts going empty (save._sheet_unplace_only)


def _full_decode_on():
    """c7x-opusmoves q90 (severity-1 ESCAPE): rvt_decode fixes its geometry STOP list from RVT_GEOM at IMPORT time; when a query (fastquery) imported it
    first, the process kept the geometry-skip decoder and every later want_all extraction (rvt_xcache.get_x_ro -> rvt_fast) cut records at GeomTable,
    dropping the nested objects that follow (e.g. FamilyInstance m_endStructId). The edit guards that scan record fields then saw nothing: measured on the
    Autodesk Structural 2024 sample, framing 611336 (end-attached 664895) move refused in a fresh process, ACCEPTED after one collect() in the same process.
    Force the full decoder for the edit pass (restored afterwards; the Rust cache key includes STOP, so no cross-contamination); fail closed if impossible."""
    for p in (EL, WL, os.path.expanduser('~/rvt-research')):
        if p not in sys.path: sys.path.insert(0, p)
    os.environ.setdefault('RVT_GEOM', '1')
    try: import rvt_decode as _D
    except ImportError: return None, None      # no decoder: the backends refuse on their own import
    st = _D.Dec.STOP
    if st: _D.Dec.STOP = ()
    if _D.Dec.STOP: raise EditError('edit refused: the record decoder of this process skips geometry objects, so the safety checks cannot see full records; nothing was changed')
    return _D, st


DROPPED_MEMBERS = {}      # c2x-opusadds q78: {partition stream: [source member indices]} dropped by _drop_empty_members in the last apply_full


def _drop_empty_members(out, d):
    """LAB opt-in (RVTBALLET_DROP_EMPTY_MEMBERS=1, c2x-opusadds q78): a delete whose element filled partition members of its own leaves them
    0 bytes long, which Revit refuses (CorruptModel, VM c2x-q62j) and the save gate refuses (empty-member rule). Drop those members instead
    (write-lab drop_empty_members: header size self-checked by a byte-exact no-op rebuild, frames by framegen); Revit 2025 VM PASS on the
    delete of our own floor ADD (c2x-opusadds-q74j). Any failure here refuses the edit; nothing is written."""
    if WL not in sys.path: sys.path.insert(0, WL)
    import cfb, drop_empty_members as DM
    try:
        c, done = DM.drop_empty(out)
        if not done: return out
        for name, em, _n, _hs in done: DROPPED_MEMBERS[name] = sorted(int(i) for i in em)      # source member indices (a delete keeps the member count until this drop); the save path declares them (savegate members_dropped)
        p = os.path.join(d, 'dropped.rvt'); cfb.write(c, p)
        with open(p, 'rb') as f: return f.read()
    except Exception as x:
        raise EditError('delete refused: it empties a compressed member and dropping it failed (%s); nothing was written' % str(x)[:160])


def apply_full(buf, ops):
    """replay ops on bytes -> new bytes (the source bytes are never modified). Backend: env RVTBALLET_EDIT_BACKEND = wledit (default) | rvtedit"""
    for o in ops or ():      # c4x-opusyears 226: '_'-keys are internal markers (_surrogate_of, _copair, _copair_split) that skip the rename pair checks; never from a caller
        if isinstance(o, dict) and any(str(k).startswith('_') for k in o): raise EditError('op for element %s carries internal key(s) %s: refused, nothing was changed' % (o.get('eid'), sorted(k for k in o if str(k).startswith('_'))))
    ops = compose(ops); _DIRTY.d = {}; DROPPED_MEMBERS.clear(); ASM_MOVED[:] = []; VP_UNPLACED[:] = []; COPAIR_DONE[:] = []; FAMRENAME_DONE[:] = []
    if not ops: return buf, []
    _sweep_stale_edit_dirs()
    d = tempfile.mkdtemp(prefix='rvtballet-edit-'); a = os.path.join(d, 'in.rvt'); b = os.path.join(d, 'out.rvt'); _D = _stop0 = None
    try:
        with open(a, 'wb') as f: f.write(buf)
        _D, _stop0 = _full_decode_on()      # c7x-opusmoves q90: guards must see FULL records in every process state
        try: deleted = (_apply_rvtedit if BACKEND() == 'rvtedit' else _apply_wledit)(a, b, ops) or []
        except struct.error as e: raise EditError('edit refused: the record layout of this file is not understood by the edit engine (%s; seen on workshared files with a short record); nothing was written' % e)
        with open(b, 'rb') as f: out = f.read()
        _dm = os.environ.get('RVTBALLET_DROP_EMPTY_MEMBERS')      # c2x-opusmoves q134: default ON for Revit 2025 files only (3 VM judge1 strict PASS: floor ADD delete c2x-opusadds-q74j, Precast CSY + CHS basic roof deletes q131/q134); other years keep the refusal (no VM witness); '0' turns it off
        if deleted and (_dm == '1' or (_dm is None and _src_year(a) in (2024, 2025))): out = _drop_empty_members(out, d)      # 2024 (c2x-opusmoves q141/q142): 4 VM judge1 strict PASS, Precast CHS/CSY 2024 ceiling + basic roof deletes, removed sets == Revit's own delete
        _check_member_limit(buf, out)
        _check_first_member(buf, out)
        return out, deleted
    finally:
        if _D is not None: _D.Dec.STOP = _stop0      # c7x-opusmoves q90
        import shutil; shutil.rmtree(d, ignore_errors=True)      # everything in it, including intermediate pass files of a failed multi-partition run


def _max_member_raw(buf):
    """largest raw (decompressed) size of any partition member in the file; 0 when there is none"""
    if WL not in sys.path: sys.path.insert(0, WL)
    import cfb, rvtw, wlpart
    big = 0
    for n, e in cfb.CFB(buf).streams().items():
        if n.startswith('Partitions/'):
            big = max([big] + [len(m['raw']) for m in wlpart.Partition(rvtw.Stream(e.data)).mem])
    return big


def _first_members(buf):
    """{partition stream name: raw size of its first member}"""
    if WL not in sys.path: sys.path.insert(0, WL)
    import cfb, rvtw, wlpart
    r = {}
    for n, e in cfb.CFB(buf).streams().items():
        if n.startswith('Partitions/'):
            m = wlpart.Partition(rvtw.Stream(e.data)).mem
            if m: r[n] = len(m[0]['raw'])
    return r


def _check_first_member(src, out):
    """c3x-rvtdiff 2026-11-15 (Revit 2024 VM verdict: iso_t3/iso_rot/iso_t3_mv = CorruptModelException 105): a full first partition member (>100000 B) that shrinks to a tiny one (<1000 B) is the layout Revit refuses"""
    try: b = _first_members(out)
    except Exception: return      # not a readable CFB at all: nothing to compare here, the savegate output verification refuses such a file (nothing is written)
    if not any(v < 1000 for v in b.values()): return      # common case: one scan of the output only
    a = _first_members(src)
    for n, v in a.items():
        if v > 100000 and b.get(n, v) < 1000:
            raise EditError('edit refused: first partition member of %s would shrink from %d to %d bytes; Revit rejects this layout, nothing written' % (n, v, b[n]))


def _check_member_limit(src, out):
    """c5x-rvttype 2026-11-13: a partition member above 131088 raw bytes (or above the largest one the source already had) is rejected by Revit (CorruptModelException) although our reader accepts it: never return such an output"""
    got = _max_member_raw(out)
    if got <= 131088: return      # the common case costs one scan of the output only
    lim = max(131088, _max_member_raw(src))
    if got > lim: raise EditError('edit refused: the result would contain a partition member of %d bytes (limit %d); Revit rejects such a file, nothing written' % (got, lim))


def _apply_wledit(a, b, ops):
    if WL not in sys.path: sys.path.insert(0, WL)
    import wledit
    ed = wledit.Editor(a)
    for o in ops:
        if o['op'] != 'set_string': raise EditError('op %s needs the rvtedit backend' % o['op'])
        if o.get('field') in ('SymbolInfo.m_name', FAMNAME_FIELD): raise EditError('type/family renames need the rvtedit backend (RVTBALLET_EDIT_BACKEND=rvtedit): the class, duplicate-name and surrogate checks run only there; nothing was changed')      # c4x-opusyears 202: the wledit path skipped them
        try: ed.set_string(o['eid'], o['field'], o['value'], match=o['match'])
        except (IndexError, KeyError, StopIteration, AssertionError, struct_error()) as e:
            raise EditError('element %d has no %s to edit (%s)' % (o['eid'], o.get('field') or ('parameter %s' % o.get('pid')), type(e).__name__))
    ed.save(b)


def _eid_val(t):
    """signed id from a trace 'EID(n)' text: 8-byte ids are unsigned 64-bit, the 4-byte layout (Revit 2019-2023 nested) prints unsigned 32-bit; negative parameter ids must compare equal across both"""
    try: v = int(str(t)[4:-1])
    except ValueError: return None
    return v - (1 << 64) if v >= (1 << 63) else v - (1 << 32) if (1 << 31) <= v < (1 << 32) else v


def _resolve_pid(ed, o):
    """explicit pid, or the single candidate id for the parameter NAME that is actually stored (as the given kind) on this element"""
    if o.get('pid') is not None: return o['pid']
    log = ed.g.e.trace(o['eid'])[3]; stored = set()
    for l in log:
        if l[1] == 'ParamValue%s.m_paramId' % o['kind']:
            v = _eid_val(l[4])
            if v is not None: stored.add(v)
    hit = [c for c in o['pids'] if c in stored]
    if not hit: raise EditError('parameter %r is not stored as a %s value on element %d: it is computed, geometry-driven or held by another record, so there is nothing to edit in place; nothing was changed' % (o.get('param'), o['kind'], o['eid']))      # c6x-rvtwrite 157: 'give pid' cannot help when 0 candidates exist
    if len(hit) != 1: raise EditError('parameter %r: %d candidate ids stored as %s on element %d (need exactly 1; give pid)' % (o.get('param'), len(hit), o['kind'], o['eid']))
    return hit[0]


def _apply_rvtedit(a, b, ops):
    """rvtedit works on ONE partition per save (env PART): in multi-partition files the ops are grouped by the partition each element lives in and applied as sequential passes (pass n reads the output of pass n-1), as rvtedit's own
    command line does. Order WITHIN a partition is the recorded order; across partitions it follows the grouping, so a delete is not allowed to share a save with edits in other partitions (its cascade could touch them)."""
    for p in (EL, WL, os.path.expanduser('~/rvt-research')):
        if p not in sys.path: sys.path.insert(0, p)
    os.environ.setdefault('RVT_GEOM', '1')
    try: import rvtedit, cfb
    except ImportError as e: raise EditError('the rvtedit backend is not available (%s); install/point RVTBALLET_EDITLAB and RVTBALLET_WRITELAB' % e)
    _lk = [(o['op'], o.get('eid')) for o in ops if o.get('op') in ('set_link_path', 'set_link_load')]
    if len(_lk) != len(set(_lk)): raise EditError('two link path (or load) ops on one link type reached the editor un-coalesced: the second works from record offsets the first shifted and flipped the load flag (c1x-rvtlink item 95c, 2024 VM-less readback); refused')
    saved_part = os.environ.get('PART'); tmps = []
    try:
        os.environ.pop('PART', None); groups = {}
        try:
            with open(a, 'rb') as f: n_parts = sum(1 for k in cfb.CFB(f.read()).streams() if k.startswith('Partitions/'))      # cheap: no model decode for single-partition files
        except Exception: n_parts = 1      # not parseable here: let the editor report the real problem
        if n_parts > 1:
            probe = rvtedit.Edit(a)
            if os.environ.get('RVTBALLET_RENAME_COPAIR_SPLIT') == '1': ops = _copair_split_ops(probe, a, ops)      # c4x-opusyears 213: opt-in until VM proof
            for o in ops:
                try:
                    pn = (getattr(probe, 'latest_partition', lambda e: None)(o['eid']) or probe.g.e.trace(o['eid'])[0])
                    if o['op'] not in ('set_link_path', 'set_link_load') and not (o['op'] in ('set_string', 'set_num') and o.get('kind') in ('AString', 'Double', 'Int') and os.environ.get('RVTBALLET_MULTIPART_PARAM') == '1') and isinstance(o.get('eid'), int) and len({q for q, *_ in probe.g.e.m.find(o['eid'])}) > 1 and os.environ.get('RVTBALLET_MULTIPART_OK') != '1':      # c5x-rvtlink 2026-11-13: the episode heuristic picked the copy Revit ignores for a 2026 link type (silent no-op the witness cannot see)
                        raise EditError('element %d has records in several partitions (Revit may read a copy this edit would not change; 2026 Electrical sample: 19%% of sampled elements, 2024 Facades: 0%%): %s refused' % (o['eid'], o['op']))
                    if o['op'] == 'rotate' and pn != probe.g.e.trace(o['eid'])[0]:      # older copy elsewhere: the reader sees the OLD copy, so the rotation could not be verified (QUEUE 59e)
                        raise EditError('element %d has records in several partitions (the edit would go to the newest copy, which the viewer cannot read back): rotate refused' % o['eid'])
                except EditError: raise
                except Exception as _pe:      # c4x-opusadds 2026-11-30: fail CLOSED. rvtedit.latest_partition raises ValueError ('copy Revit reads is ambiguous, refused')
                    # for elements with records in several partitions whose row f1 names no single-copy layer (2026 Electrical: 1403442 in P39+P41); swallowing it dropped
                    # the partition pin and only a later backend mismatch happened to refuse
                    _allcopies = o['op'] in ('set_link_path', 'set_link_load') or (o['op'] in ('set_string', 'set_num') and o.get('kind') in ('AString', 'Double', 'Int') and os.environ.get('RVTBALLET_MULTIPART_PARAM') == '1')      # these edit EVERY copy (below)
                    if isinstance(o.get('eid'), int) and not _allcopies: raise EditError('element %d has records in several partitions and it cannot be told which copy Revit reads (%s): %s refused; nothing was changed' % (o['eid'], str(_pe)[:160], o['op']))
                    pn = None
                if o['op'] in ('set_link_path', 'set_link_load') or (o['op'] in ('set_string', 'set_num') and o.get('kind') in ('AString', 'Double', 'Int') and os.environ.get('RVTBALLET_MULTIPART_PARAM') == '1'):      # c5x-rvtlink: edit EVERY partition copy of the link type (2026 Electrical: 39 and 41, Revit reads 41); one pass per partition
                    try: _ps = sorted({str(q) for q, *_ in probe.g.e.m.find(o['eid'])})
                    except Exception: _ps = []
                    if len(_ps) > 1:
                        for q in _ps: groups.setdefault(q, []).append(o)
                        continue
                groups.setdefault(pn, []).append(o)
            del probe
            if len(groups) > 1 and any(o['op'] == 'delete' for o in ops): raise EditError('a delete cannot be saved together with edits in other partitions of this file (the order across partitions is not preserved): save the delete separately')
        else: groups[None] = list(ops)
        deleted = []; cur = a
        passes = []      # (partition, ops): the editor computes a move/rotate from the ORIGINAL record and refuses a second one on the same element in a session, so a move and a rotate of one element go to consecutive passes (pass 2 reads the output of pass 1, like two saves in a row)
        for pn, grp in groups.items():
            chunk, hit = [], set()
            for o in grp:
                if o['op'] in ('move', 'rotate'):
                    if o['eid'] in hit: passes.append((pn, chunk)); chunk, hit = [], set()
                    hit.add(o['eid'])
                chunk.append(o)
            passes.append((pn, chunk))
        for n, (pn, grp) in enumerate(passes):
            last = n == len(passes) - 1; out = b if last else os.path.join(os.path.dirname(b), 'pass%d.rvt' % n)
            if pn: os.environ['PART'] = str(pn)
            else: os.environ.pop('PART', None)
            if not last: tmps.append(out)
            deleted += _rvtedit_pass(cur, out, grp)
            cur = out
        return deleted
    finally:
        for t in tmps:
            try: os.remove(t)
            except OSError: pass
        if saved_part is None: os.environ.pop('PART', None)
        else: os.environ['PART'] = saved_part


def _body(ed, eid):
    """buffer that the trace offsets of element eid index: the element's own partition body (ed.g.bj is another buffer on some files, e.g. 2020 Hyperloop: reads there were garbage, c7x-rvtmove item 25)"""
    try: return ed.g.e.m.parts[ed.g.e.trace(eid)[0]]['joined']
    except Exception: return ed.g.bj


def _trf_or(ed, eid):
    """first Trf.m_or triple of the element record (own partition), or None"""
    import struct
    try:
        l = [x for x in ed.g.e.trace(eid)[3] if x[1] == 'Trf.m_or']
        return struct.unpack_from('<3d', _body(ed, eid), l[0][2]) if l else None
    except Exception: return None


WALL_ISO_EMPTY = ('Element.m_constrInfo', 'VWall.m_embeddedTo', 'CurveDriver.m_sideJoins', 'CurveDriver.m_controlJoinsSet', 'VWallDriver.m_noJoinAtMidEnds',
                  'WallJoinTweakGStep.m_affectedEdgesTags', 'WallJoinTweakGStep.m_idGeomJoined', 'WallJoinTweakGStep.m_healingParents')
WALL_COMOVE_YEARS = (2025,)      # c6x-rvtread 413/414: Revit 2025 VM witness for wall + hosted dependents ONLY (Facades 2025 802674 +1 ft, window 802675 follows, dump differs in the wall line only); needs RVTBALLET_ENABLE_WALL_COMOVE=1; isolated 2025 walls stay refused
WALL_MOVE_YEARS = (2024, 2025, 2026)      # c1x-rvtmove 2026-11-30: 2025 added (Facades 802696 j16+j94 twin, writer-added 1032723 judge1 PASS); isolated SWall move, Revit VM full readback: 2024 Facades vendor sample 802667 (location +1, bbox +1, 5619 elements, only the wall differs) and writer-added isolated walls 2024/2026


def _wall_not_isolated(ed, eid):
    """reasons why SWall eid is NOT an isolated straight wall (empty list = isolated): the same record predicate as the isolated-wall rotate (rvtedit._rotated_wall):
    no joins, embeds, constraints, join tweaks or lock, a straight location line and its 4 face planes. Revit-made moves of joined walls rewrite the neighbours
    (end params, envelopes, edge history: Site 2024 1139388, Structural 2024 585072), which the writer does not do (c3x-opusmoves 2026-11-22)."""
    T = ed.g.template(eid); vals = {n: (o, e, v) for n, o, e, v in T['log']}
    bad = [n.split('.')[-1] for n in WALL_ISO_EMPTY if not (n in vals and vals[n][1] - vals[n][0] == 4 and str(vals[n][2]) in ('[]', 'None', '0', '()'))]
    if 'Element.m_locked' in vals and str(vals['Element.m_locked'][2]) not in ('0', 'False'): bad.append('locked')
    if 'GLine.m_origin' not in vals: bad.append('no straight location line')
    if sum(1 for n, *_ in T['log'] if n == 'Plane.m_origin') < 4: bad.append('face planes')
    h = _hosted_on(ed, eid)      # c1x-opusmoves 2026-11-22: Facades 2024 wall 802674 hosts window 802675 (InsertableInst.m_hostId) that its header deletion list does not name, so rvtedit's dependents() missed it and the wall alone was moved
    if h: bad.append('hosts %d element(s) %s' % (len(h), h[:4]))
    return bad


WALL_HOST_PARENT_CATS = (-2000014, -2000023)      # Windows, Doors: nested-assembly move Revit-verified (house3 2024 window 301612 + 4 nested generic models)


def _move_wall_with_hosted(ed, o):
    """move an otherwise isolated straight wall together with the doors/windows it hosts (opt-in RVTBALLET_ENABLE_WALL_COMOVE=1 until our output is VM-verified).
    Revit twin opm_hwmv802674 (Facades 2024 wall 802674 +1 ft x, c1x-opusmoves 2026-11-22): the wall's GLine + 4 face planes shift by the delta and each hosted
    instance (window 802675 and its 4 nested generic models 802676-802679) shifts ONLY Trf.m_or by the same delta; m_hostParam unchanged, no opening/cut record
    changes (Revit adds a runtime WallRunTimeData and an overlap PostedWarningElem, both optional). tools/rvt_stale_dependents.py: 0 on the twin.
    Refused when anything else depends on the wall (dimensions, non-door/window instances) or a hosted instance hosts others / is pinned."""
    eid = o['eid']; hosted = set(_hosted_on(ed, eid))
    parents, kids = [], set()
    glines = []
    for h in sorted(hosted):
        T = ed.g.template(h)
        if T['cls'] == 'CurtainGridLine' and os.environ.get('RVTBALLET_ENABLE_CURTAINMOVE') == '1': glines.append(h); continue      # twin mvcwg25 (Revit 2025, 4-panel curtain wall +1 ft x): each grid line changes GLine.m_origin + header outline only
        if T['cls'] != 'FamilyInstance': raise EditError('element %d is a wall hosting %s %d: only hosted doors/windows can move with their wall; refused, nothing changed' % (eid, T['cls'], h))
        own = ed._generated_owner(T, h)
        if own and own[1] in hosted: kids.add(h); continue
        if own: raise EditError('element %d is a wall hosting %d, which is generated by %s %d: refused, nothing changed' % (eid, h, own[0], own[1]))
        if ed._category(T) not in WALL_HOST_PARENT_CATS + ((-2000170, -2000171) if os.environ.get('RVTBALLET_ENABLE_CURTAINMOVE') == '1' else ()): raise EditError('element %d is a wall hosting instance %d (category %s): only doors/windows have a Revit-verified co-move; refused, nothing changed' % (eid, h, ed._category(T)))
        if _is_pinned(ed, h): raise EditError('element %d is a wall hosting pinned instance %d: Revit keeps pinned elements, refused; nothing changed' % (eid, h))
        if _hosted_on(ed, h): raise EditError('element %d is a wall hosting %d, which hosts %s itself: refused, nothing changed' % (eid, h, _hosted_on(ed, h)[:4]))
        parents.append(h)
    for p in parents:
        kids.update(ed._nested_children(ed.g.template(p), p))
    for _h in parents + sorted(kids): _room_member_refuse(ed, {'eid': _h}, 'move')      # q98b: co-moved door/window storing its room
    if kids - hosted - set(parents): raise EditError('element %d is a wall whose hosted assemblies have sub-components %s not hosted on it: refused, nothing changed' % (eid, sorted(kids - hosted)[:4]))
    ext = _refs_to(ed, hosted | {eid}, hosted | {eid})
    if os.environ.get('RVTBALLET_ENABLE_CURTAINMOVE') == '1': ext = [x for x in ext if x[1] != 'AnalyticalPanel']      # twin mvcw25 (Revit 2025 curtain wall +1 ft x): the AnalyticalPanel record naming the wall/panel is unchanged
    if ext: raise EditError('element %d is a wall whose hosted doors/windows are named by other records %s (tags, dimensions, constraints): they would keep the old position; refused, nothing changed' % (eid, ext[:4]))
    other = [(i, ed.g.e.trace(i)[2].get('class')) for i in ed.dependents(eid) if i not in hosted]
    other = [x for x in other if x[1] in ('FamilyInstance', 'LinearDimString')]
    if other: raise EditError('element %d is a wall with dependents other than its hosted doors/windows (%s): refused, nothing changed' % (eid, other[:3]))
    old = os.environ.get('RVTEDIT_MOVE_WALL_DEPS'); os.environ['RVTEDIT_MOVE_WALL_DEPS'] = '1'
    try: ed.move(eid, o['dx'], o['dy'], o['dz'])      # wall first: rvtedit then keeps m_hostParam of instances whose host moved in this session (Revit twin 593220)
    finally:
        if old is None: os.environ.pop('RVTEDIT_MOVE_WALL_DEPS', None)
        else: os.environ['RVTEDIT_MOVE_WALL_DEPS'] = old
    for gl in glines: _shift_gridline(ed, gl, (o['dx'], o['dy'], o['dz']))
    for p in parents: ed.move(p, o['dx'], o['dy'], o['dz'])      # nested assembly logic moves the parent's sub-components (Trf only); the off-wall check still refuses perpendicular moves
    MOVE_EXTRA.extend(sorted((hosted | kids | set(parents) | set(glines)) - {eid}))      # c6x-rvtread 416: the hosted instances' records change too; declare them so the product verify does not flag them as undeclared (2025 SAVE AS verify_failed 'changed el:802675')

RAIL_SHIFT_CLS = ('VarSketch', 'BaseRailingSym', 'CurveElem', 'TopRail', 'ContinuousRailSymbol', 'Path3d', 'ProfileRefPlane')
RAIL_OUTER_OK = ('SketchPlane', 'RefPlane', 'LinearDimString')


def _move_railing(ed, o):
    """freestanding railing move (opt-in RVTBALLET_ENABLE_RAILMOVE=1): Revit 2025 twin mvrl25 (API-made railing +1 ft x) changes exactly the railing, its sketch,
    path and rail child records (class set RAIL_SHIFT_CLS): every Plane/GLine origin and ProfileRefPlane attachment point, the header outline and the zone caches all +d.
    Refused when a record outside that set (stair, host, tag, constraint...) names a member, or a member names an instance-like record."""
    import rvt_xcache, re as _re
    eid = o['eid']; d = (o['dx'], o['dy'], o['dz']); R = rvt_xcache.get_x_ro(ed.src)['recs']; pat = _re.compile(r'EID\((\d+)\)')
    cls = {int(k[0]): str(k[1]) for k in R}; refs = {int(k[0]): {int(x) for x in pat.findall(str(r.get('fields')))} for k, r in R.items() if int(k[0]) >= eid - 40}
    mem, todo = {eid}, [eid]
    while todo:
        x = todo.pop()
        for y in refs.get(x, ()):
            if y not in mem and cls.get(y) in RAIL_SHIFT_CLS and y in refs and x in refs[y] | {x}: mem.add(y); todo.append(y)
    for k, r in R.items():
        i = int(k[0])
        if i >= eid - 40 and i not in mem and refs.get(i, set()) & mem and str(k[1]) not in RAIL_OUTER_OK: raise EditError('railing %d: record %d (%s) names the railing or its children (stair/host/tag/constraint): refused, nothing changed' % (eid, i, k[1]))
    for m in mem:
        for y in refs.get(m, ()):
            if 0 < y < 2 ** 40 and y not in mem and y >= eid - 40 and cls.get(y) not in RAIL_OUTER_OK: raise EditError('railing %d: member %d names %d (%s) which is not a witnessed railing child: refused, nothing changed' % (eid, m, y, cls.get(y)))
    if cls.get(eid) != 'BaseRailing' or not {'VarSketch', 'TopRail', 'Path3d'} <= {cls[m] for m in mem}: raise EditError('railing %d: layout not witnessed (members %s): refused, nothing changed' % (eid, sorted({cls[m] for m in mem})))
    mem = {m for m in mem if cls[m] != 'BaseRailingSym'}      # no origin field and a header-list entry may only change with decoded content (savegate 392): left untouched, not declared (save gate 'not_applied')
    for m in sorted(mem): _shift_gridline(ed, m, d, names=('Plane.m_origin', 'GLine.m_origin', 'ProfileRefPlane.m_attachmentPoint'), one=False, hdr_optional=True, hdr_skip_nofield=(cls[m] == 'BaseRailingSym'))      # savegate item 392: a header-list entry may only change when decoded content does; the symbol record has no origin field
    MOVE_EXTRA.extend(sorted(mem - {eid}))


def _shift_gridline(ed, e, d, names=('GLine.m_origin',), one=True, hdr_optional=False, hdr_skip_nofield=False):
    """curtain grid line: GLine.m_origin += d and the header Outline.m_minmax += d (Revit 2025 twin mvcwg25); refused for any other layout"""
    import struct as _st
    g = ed.g; f = [l for l in g.e.trace(e)[3] if l[1] in names and l[3] - l[2] == 24]
    if one and len(f) != 1: raise EditError('curtain grid line %d: layout not witnessed (%d GLine origins); refused, nothing changed' % (e, len(f)))
    if g.e.trace(e)[0] != g.pn: raise EditError('curtain grid line %d lives in another partition; refused, nothing changed' % e)
    B = _body(ed, e)
    if f: ed._rec_edit(e, [(x[2], 24, _st.pack('<3d', *[a + b for a, b in zip(_st.unpack_from('<3d', B, x[2]), d)])) for x in f])
    T = g.template(e); h = bytearray(T['hdr']); hf = [] if (hdr_skip_nofield and not f) else [(a, b) for n, a, b, v in T['hlog'] if n == 'Outline.m_minmax' and b - a == 48]
    if len(hf) != 1 and not (hdr_optional and not hf): raise EditError('curtain grid line %d: header outline not found; refused, nothing changed' % e)
    if hf: v = _st.unpack_from('<6d', h, hf[0][0]); _st.pack_into('<6d', h, hf[0][0], *[x + d[i % 3] for i, x in enumerate(v)]); g.replace_existing(e, hdr=bytes(h))
    import zlib as _zl
    W = g.W; hs = 12 + W; pt = g.pt      # geometry cache (zone) records: same rule as _move_roof (GRep bboxes, Plane/GLine origins +d, Adler stamp restored)
    for st, ln in g.locate(e)['zone']:
        z = bytearray(g.bj[st:st + ln])
        if _st.unpack_from('<I', z, 4 + W + 4)[0] != ln - hs or _st.unpack_from('<I', z, 4 + W)[0] != _zl.adler32(bytes(z[4 + W + 8:])) & 0xffffffff: raise EditError('curtain grid line %d: zone record is not the witnessed layout; refused, nothing changed' % e)
        dec = g.e.m.dec; dec.log = []; dec.trace = True
        try: dec.record(g.bj, st, False)
        except Exception as x: raise EditError('curtain grid line %d: zone record does not decode (%s); refused, nothing changed' % (e, str(x)[:80]))
        n = 0
        for l in dec.log:
            q = l[2] - st
            if l[1] in ('GRep.m_bBox', 'GRep.m_tightbBox') and l[3] - l[2] == 48:
                v = _st.unpack_from('<6d', z, q); _st.pack_into('<6d', z, q, *[x + d[i % 3] for i, x in enumerate(v)]); n += 1
            elif l[1] in ('Plane.m_origin', 'GLine.m_origin', 'ProfileRefPlane.m_attachmentPoint') and l[3] - l[2] == 24:
                v = _st.unpack_from('<3d', z, q); _st.pack_into('<3d', z, q, *[x + d[i] for i, x in enumerate(v)]); n += 1
        if dec.log and not n: raise EditError('curtain grid line %d: zone record has no bbox/origin fields; refused, nothing changed' % e)
        _st.pack_into('<I', z, 4 + W, _zl.adler32(bytes(z[4 + W + 8:])) & 0xffffffff)
        g.edits = getattr(g, 'edits', []) + [(st + ln + 0.25, lambda st=st, ln=ln, z=bytes(z): pt.replace(st, ln, z))]


def _grp_refuse(ed, o):
    """a group member (GroupMembership.m_groupId names a real group) is not moved or rotated alone: Revit allows it only in group edit mode, where every
    instance of the group type changes; a record move would make this instance diverge (Facades 2024 member 837843 of group 840774 was accepted here;
    the product save already refused it via save.membership, c1x-opusmoves 2026-11-23: defense in depth for apply_full callers)"""
    if os.environ.get('RVTBALLET_MOVE_ANY') == '1': return
    try: dopt = _field64(ed, o['eid'], 'Element.m_designOptionId')      # c7x-opusmoves item 62: Revit edits option elements only inside that option's edit mode; the in-place SAVE refused (save.membership) but SAVE AS and apply_full callers did not
    except (IndexError, KeyError, StopIteration): dopt = None
    if dopt is not None and not _noid(dopt): raise EditError('element %d belongs to design option %d: moving or rotating a design-option element is refused (Revit edits it only in that option\'s edit mode; not reproduced); nothing changed' % (o['eid'], dopt))
    try: g = _field64(ed, o['eid'], 'GroupMembership.m_groupId')
    except (IndexError, KeyError, StopIteration): return
    if g is not None and not _noid(g):
        try: gc = ed.g.e.trace(g)[2].get('class')
        except Exception: gc = None
        if gc == 'Pattern': raise EditError('element %d is a member of array %d (Pattern): Revit re-spaces every array member when one moves (Revit twin opm_grpmv840774: 21 groups shifted by d*(n-i)/n, far end fixed), which the writer does not reproduce, so the move is refused; nothing changed' % (o['eid'], g))      # c2x-opusmoves item 10
        raise EditError('element %d is a member of group %d: moving or rotating one member alone is refused (Revit only allows it in group edit mode, changing every instance); nothing changed' % (o['eid'], g))


def _refs_to(ed, ids, exclude):
    """(id, class) of records outside `exclude` whose fields name any of `ids` (raw EID scan of the source record index)"""
    import rvt_xcache, re as _re
    pat = _re.compile(r'EID\((\d+)\)'); ids = set(ids)
    return [(int(k[0]), str(k[1])) for k, r in rvt_xcache.get_x_ro(ed.src)['recs'].items() if int(k[0]) not in exclude and ids & {int(x) for x in pat.findall(str(r.get('fields')))}]


_ATTACHMAP = {}
_ATTACH_FIELDS = ('m_endStructId', 'm_otherId')      # structural framing / brace end attached to a column or beam (FamInstCurveDriver end join)


def _struct_attached(ed, eid):
    """(id, class, field) of records whose end is ATTACHED to eid (framing m_endStructId / m_otherId) or that are eid's coupled analytical model
    (AnalyticalModel* m_ownerElementId, 2020-2022). Revit moves/rotates these together with eid (VM twin j87, 2021+2022 rst_basic column 1436414 +0.5,+0.25:
    braces 1436416/1437055, beam 1046402, analytical column 1436415, analytical beams, Hub nodes and a LineLoad all changed in Revit's own move);
    the writer moves only eid, so Revit opened our file clean but with the framing left behind (semantic ESCAPE found by c4x-opusyears 74).
    Map built once per source file."""
    import rvt_xcache, re as _re
    st = os.stat(ed.src); key = (os.path.abspath(ed.src), st.st_size, st.st_mtime_ns)
    if key not in _ATTACHMAP:
        pat = _re.compile(r"'(m_endStructId|m_otherId|m_ownerElementId)': EID\((\d+)\)"); m = {}
        for k, r in rvt_xcache.get_x_ro(ed.src)['recs'].items():
            cls = str(k[1]) if len(k) > 1 else ''
            for fn, h in set(pat.findall(str(r.get('fields')))):
                if int(h) == int(k[0]): continue
                if fn == 'm_ownerElementId' and not cls.startswith('Analytical'): continue
                m.setdefault(int(h), []).append((int(k[0]), cls, fn))
        _ATTACHMAP.clear(); _ATTACHMAP[key] = m
    return sorted(_ATTACHMAP[key].get(int(eid), ()))


HOST_CUT_CLASSES = ('SWall', 'Wall', 'Floor', 'ProfileRoof', 'ExtrusionRoof', 'Roof', 'Ceiling', 'FootPrintRoof', 'SlabEdge')


def _refuse_inexact_bbox_rotate(ed, o):
    """c1x-rvtmatrix 284a (severity 1): a FamilyInstance rotated by an angle that is not a multiple of 90 deg gets a cached bbox derived from the
    rotated OLD bbox (too big); the Revit twin stores the tight bbox (Facades 2024 834271 rotate 30: extent 2.755x2.164 vs 2.423x2.000 ft, judge1 FAIL).
    Multiples of 90 permute the axis-aligned box exactly, so only those are accepted. RVTBALLET_ROTATE_ANY_ANGLE=1 is a research bypass."""
    if os.environ.get('RVTBALLET_ROTATE_ANY_ANGLE') == '1': return
    try: cls = ed.g.e.trace(o['eid'])[2].get('class')
    except Exception: cls = None
    if cls != 'FamilyInstance': return
    import math
    r = math.remainder(o['deg'], 90.0)
    if abs(r) > 1e-9: raise EditError('element %d: rotate by %.6g degrees refused: only multiples of 90 degrees keep the cached bounding box exact (Revit stores the tight box of the rotated geometry, which is not derivable from the old box); nothing was changed' % (o['eid'], o['deg']))


def _refuse_hosted_insert(ed, o, what):
    """refuse moving/rotating a family instance that is hosted by (cuts) a wall/floor/roof/ceiling on its own. Strict VM twin
    (c3x-opusjudge 2026-11-28, Autodesk Facades 2024, window 802675 +0.5 ft in wall 802674): Revit recomputes the host's cut
    geometry (wall Volume 22.523 -> 22.797, Area 27.03 -> 27.36); our output kept the host at the old values (opening stale).
    Same class in the ledger: 2020 Commercial/Residential door+window moves, 2021 Arch_Link window move (strict FAIL, host changed).
    The wall+hosted co-move (_move_wall_with_hosted) is a different path and not affected."""
    if os.environ.get('RVTBALLET_MOVE_HOSTED_INSERT') == '1': return      # research bypass only
    try: tr = ed.g.e.trace(o['eid'])
    except Exception: return
    if tr[2].get('class') != 'FamilyInstance': return
    hid = [l for l in tr[3] if l[1] == 'InsertableInst.m_hostId']
    if not hid: return
    host = _eid_val(hid[0][4]) if len(hid[0]) > 4 else None
    if host is None or _noid(host) or host <= 0: return
    try: hc = ed.g.e.trace(host)[2].get('class') or ''
    except Exception: hc = ''
    if hc in HOST_CUT_CLASSES or not hc:
        raise EditError('element %d is hosted by %s %d: Revit recomputes the host opening/cut when an insert moves (wall volume in the Revit twin), a byte %s leaves it stale; move the host with its inserts or edit in Revit. Nothing was changed' % (o['eid'], hc or 'element', host, what))


def _refuse_vertical_workplane(ed, o):
    """rotate about Z of a work-plane-based family instance whose host plane is not horizontal is an error in Revit (the instance would leave its plane); refuse it. Unreadable plane -> refuse too (fail closed)."""
    import struct as _s
    tr = ed.g.e.trace(o['eid']); ld = {l[1]: l for l in tr[3]}
    wp = ld.get('FamilyInstance.m_workPlaneBased')
    if not wp or _s.unpack_from('<B', _body(ed, o['eid']), wp[2])[0] != 1: return
    hid = ld.get('InsertableInst.m_hostId')
    if not hid: return
    host = hid[4] if len(hid) > 4 else None
    try: host = int(str(host).split('(')[1].split(')')[0]) if not isinstance(host, int) else host
    except Exception: host = None
    if host is None or host <= 0 or host >= 0xFFFFFF00: return
    try:
        ht = ed.g.e.trace(host); hb = _body(ed, host); hl = {l[1]: l for l in ht[3]}
        if ht[2].get('class') != 'SketchPlane': return
        xv = _s.unpack_from('<3d', hb, hl['Plane.m_xVec'][2]); yv = _s.unpack_from('<3d', hb, hl['Plane.m_yVec'][2])
        nz = xv[0] * yv[1] - xv[1] * yv[0]; nx = xv[1] * yv[2] - xv[2] * yv[1]; ny = xv[2] * yv[0] - xv[0] * yv[2]
        if abs(nx) < 1e-9 and abs(ny) < 1e-9 and abs(nz) > 0.5: return
        why = 'its work plane is not horizontal'
    except Exception: why = 'its work plane could not be read'
    raise EditError('element %d: rotate refused, it is a work-plane-based family instance and %s (Revit 2022 rolls back a Z rotation off the plane: "Can\'t rotate element into this position"); nothing changed' % (o['eid'], why))


_GEOMIDS = {}


def _geom_derived(ed, eid):
    """ids named by eid's OWN geometry-generator lists ('m_ids': [EID(..)]), other than itself and 'no element'. Revit 2026 twin (c7x-opusmoves q65 j114,
    Autodesk Facades 2026, Wall.AddAttachment top of wall 802667 to a new roof 1412803): the attachment is stored only in the WALL's record (new GeomGenerator
    m_ids -> roof); the roof does not name the wall, so _struct_attached (target -> records naming it) cannot see it. Same shape on 25 Facades 2024 walls naming
    a RefPlane. Revit re-solves such a wall's top/base when it moves; the byte move does not. Map built once per source file."""
    import rvt_xcache, re as _re
    st = os.stat(ed.src); key = (os.path.abspath(ed.src), st.st_size, st.st_mtime_ns)
    if key not in _GEOMIDS:
        pl = _re.compile(r"'m_ids': \[([^\]]*)\]"); pe = _re.compile(r'EID\((\d+)\)'); m = {}
        for k, r in rvt_xcache.get_x_ro(ed.src)['recs'].items():
            s = str(r.get('fields'))
            if "'m_ids'" not in s: continue
            ids = {int(x) for g in pl.findall(s) for x in pe.findall(g)} - {int(k[0])}
            ids = sorted(i for i in ids if not _noid(i) and i > 0)
            if ids: m.setdefault(int(k[0]), set()).update(ids)
        _GEOMIDS.clear(); _GEOMIDS[key] = m
    return sorted(_GEOMIDS[key].get(int(eid), ()))


def _refuse_attached(ed, o, verb):
    if os.environ.get('RVTBALLET_MOVE_ANY') == '1' or os.environ.get('RVTBALLET_ATTACH_CHECK', '1') == '0': return
    g = _geom_derived(ed, o['eid'])
    if g: raise EditError('element %d: %s refused, its own geometry is derived from %d other element(s) %s (e.g. a wall top/base attached to a roof, floor or reference plane); Revit re-solves it when it %ss, the writer would not; nothing changed' % (o['eid'], verb, len(g), g[:4], verb))
    a = _struct_attached(ed, o['eid'])
    if a: raise EditError('element %d: %s refused, %d element(s) are attached to it or are its analytical model %s; Revit %ss them with it (framing ends, analytical nodes, loads), the writer would leave them behind; nothing changed' % (o['eid'], verb, len(a), [x[:2] for x in a[:4]], verb))


_HOSTMAP = {}


def _hosted_on(ed, eid):
    """ids of elements whose record names eid as host or embedding wall (m_hostId / m_embeddedTo), from the record index of the source file.
    The host -> hosted map is built once per source file (one record-index load; it used to reload the whole index per call, and the co-move calls it per hosted parent)"""
    import rvt_xcache, re as _re
    st = os.stat(ed.src); key = (os.path.abspath(ed.src), st.st_size, st.st_mtime_ns)
    if key not in _HOSTMAP:
        pat = _re.compile(r"'m_(?:hostId|embeddedTo)': EID\((\d+)\)"); m = {}
        for k, r in rvt_xcache.get_x_ro(ed.src)['recs'].items():
            for h in set(pat.findall(str(r.get('fields')))):
                if int(h) != int(k[0]): m.setdefault(int(h), []).append(int(k[0]))
        _HOSTMAP.clear(); _HOSTMAP[key] = m
    return sorted(_HOSTMAP[key].get(int(eid), ()))


def _is_pinned(ed, eid):
    """Element.m_locked (Revit Pinned): Revit-made witness, Grid 1363058 HVAC 2024 pinned by the API flips exactly Element.m_locked 0 -> 1. Revit's own API refuses to move a pinned element, so we refuse too."""
    try:
        for l in ed.g.e.trace(eid)[3]:
            if l[1].startswith('Element.m_locked') and l[3] - l[2] == 1: return _body(ed, eid)[l[2]] != 0
    except Exception: return False
    return False


def _field_w(ed, eid, name):
    """(value, width) of the first element-id field `name` of element eid: 8 bytes in Revit 2024+, 4 bytes in Revit 2020-2023 (measured: FamilyInstance.m_masterSymbolId,
    FamilySymbol.m_familyId / m_masterId, Symbol.m_renderStyleId are 4 bytes on Autodesk rst_basic 2021, 8 on Snowdon 2024). (None, None) when absent."""
    import struct
    for l in ed.g.e.trace(eid)[3]:
        if l[1] == name and l[3] - l[2] in (4, 8): return struct.unpack_from('<Q' if l[3] - l[2] == 8 else '<I', _body(ed, eid), l[2])[0], l[3] - l[2]
    return None, None


def _field64(ed, eid, name):
    """element-id field value, width-aware (the name is historic: before c6x-opusyears it read 8-byte fields only and returned None on every 2020-2023 record,
    so the derived-symbol guards below passed a derived pre-2024 symbol as 'not derived'); compare 'no element' with _noid, never with 0xFFFFFFFFFFFFFFFF"""
    return _field_w(ed, eid, name)[0]


def _set_link_path(ed, o):
    """RvtLinkSymbol path: rewrite ModelPath.m_path, the std::pair<AString,AString>.second copy and the old path inside ExternalResourceRef.m_displayPath (Revit 2024 VM: same length and +14 chars open clean, readback = new path). Refused unless the record has ModelPath.m_path."""
    import struct
    from rvtedit import _u16
    if os.environ.get('RVTBALLET_LINKPATH_ANY_YEAR') != '1':      # Revit-verified on 2024 only (VM); other years: layout not confirmed
        import re as _re, cfb as _cfb
        try: fy = int(_re.search(r'(20[12]\d)', bytes(_cfb.CFB(open(ed.src, 'rb').read()).streams()['BasicFileInfo'].data).decode('utf-16le', 'ignore')).group(1))
        except Exception: raise EditError('link path edit refused: cannot read the Revit version of the file')
        if fy not in (2024, 2025, 2026): raise EditError('link path edit is only verified on Revit 2024/2025/2026 files (this file is %d): refused' % fy)
    try: log = ed.g.e.trace(o['eid'])[3]
    except (IndexError, KeyError, StopIteration, OverflowError, TypeError, ValueError): raise EditError('element %r does not exist in this file: link path edit refused' % (o['eid'],))
    olds = [l for l in log if l[1] == 'ModelPath.m_path']
    if not olds: raise EditError('element %d is not a link type (no ModelPath.m_path): link path edit refused' % o['eid'])
    try: _parts = {pn for pn, *_ in ed.g.e.m.find(o['eid'])}
    except Exception: _parts = set()
    if len(_parts) > 1 and not os.environ.get('PART'): raise EditError('element %d has records in several partitions (%s): Revit may read a copy this edit does not change (Revit 2026 VM 2026-11-13, silent no-op): link path edit refused' % (o['eid'], ', '.join(sorted(map(str, _parts)))))
    def full(l):
        b = _body(ed, o['eid']); n = struct.unpack_from('<I', b, l[2])[0]; return bytes(b[l[2] + 4:l[2] + 4 + 2 * n]).decode('utf-16le')      # the element's own partition body (ed.g.bj is another buffer on 2025 files: reads were garbage)
    try: old = full(olds[0])      # the reader's l[4] is display-truncated (60 chars): using it duplicated the tail of long paths inside the display path
    except (UnicodeDecodeError, struct.error): raise EditError('element %d: the link path bytes do not decode as the verified (2024) layout: refused' % o['eid'])
    if not isinstance(old, str) or not old: raise EditError('element %d: existing link path is empty or unreadable: refused' % o['eid'])
    # Revit 2024 VM 2026-11-13 (c5x-rvtlink, 6 odd-path variants): <>|?*, '..' segments, reserved device names and trailing dot/space opened without repair but gave NotFound/normalised/mismatched paths: refuse them
    import re as _re2
    _v = o['value']
    if not isinstance(_v, str) or not _v or _re2.search(r'[<>"|?*\x00-\x1f]', _v): raise EditError('link path has empty value or characters Windows forbids (<>"|?* or control): refused')
    try: _v.encode('utf-16-le')
    except UnicodeEncodeError: raise EditError('link path has an unpaired surrogate (not valid UTF-16): refused')
    if len(_v) > 259: raise EditError('link path is %d chars (> 259, Windows MAX_PATH): refused, Revit behaviour beyond it is untested' % len(_v))
    if ':' in _v and not _re2.fullmatch(r'[A-Za-z]:[\\/][^:]*', _v): raise EditError("link path has a ':' that is not the drive designator (Windows forbids it in names; NTFS stream syntax): refused")
    if _re2.search(r'[\\/]$', _v) or _re2.search(r'(?<!^)[\\/]{2,}', _v): raise EditError('link path ends with a separator or has an empty segment (a directory / a path Windows normalises, the stored path would not match): refused')
    if '/' in _v: raise EditError("link path contains '/': Revit 2024 VM 2026-11-16 (rb93) drops the directory of such a path and reads back the bare file name, so it is not a separator there; use backslashes: refused")
    _segs = [x for x in _re2.split(r'[\\/]', _v) if x]
    if any(x in ('.', '..') for x in _segs): raise EditError("link path contains '.' or '..' segments (Revit normalises them, the stored path would not match): refused")
    if any(x != x.rstrip(' .') or _re2.fullmatch(r'(?i)(con|prn|aux|nul|com[1-9]|lpt[1-9])(\..*)?', x) for x in _segs): raise EditError('link path has a reserved device name or a segment ending in dot or space: refused')
    # Revit keeps ONE link type per linked file: two link types on one path both fail to load (Revit 2024 VM 2026-11-13, c5x-rvtlink), so refuse a path another link type already has
    try:
        import sys as _sys
        for _pth in ('~/rvt-research', '~/rvt-research/write-lab'):
            if os.path.expanduser(_pth) not in _sys.path: _sys.path.insert(0, os.path.expanduser(_pth))
        from . import save as _sv; _P = _sv._read_params(open(ed.src, 'rb').read())
        _others = [e for e, d in _P.items() if e != o['eid'] and isinstance(d, dict) and d.get('class') == 'RvtLinkSymbol']
    except Exception: raise EditError('link path edit refused: cannot list the other link types to check for a duplicate path')
    import unicodedata as _ud
    _nrm = lambda t: _ud.normalize('NFC', t.replace('/', '\\')).casefold()      # NFC/NFD and case variants of one name are one file on Windows
    _nv = _nrm(o['value'])
    for _e in _others:
        for _l in ed.g.e.trace(_e)[3]:
            if _l[1] == 'ModelPath.m_path':
                _n = struct.unpack_from('<I', _body(ed, _e), _l[2])[0]; _op = bytes(_body(ed, _e)[_l[2] + 4:_l[2] + 4 + 2 * _n]).decode('utf-16le', 'replace')
                if _nrm(_op) == _nv: raise EditError('link type %d already points at %r: Revit keeps one link type per file (two on one path both fail to load); nothing was changed' % (_e, _op))
                break
    _pend = getattr(ed, '_lp_pending', None)
    if _pend is None: _pend = ed._lp_pending = {}      # eid -> normalised path set earlier in THIS apply (the loop above reads only the source file)
    for _e, _pv in _pend.items():
        if _e != o['eid'] and _pv == _nv: raise EditError('link type %d was already given this path in the same edit batch: Revit keeps one link type per file (two on one path both fail to load); nothing was changed' % _e)
    if o['value'] == old: raise EditError('link type %d already has this path: nothing to change (a same-value edit rewrote and re-compressed the whole partition; refused, file untouched)' % o['eid'])
    edits = []
    for l in log:
        if l[1] in ('ModelPath.m_path', 'std::pair< AString, AString >.second') and full(l) == old: edits.append((l[2], l[3] - l[2], _u16(o['value'])))
        if l[1] == 'ExternalResourceRef.m_displayPath':
            d = full(l)
            if d.endswith(old): nd = d[:-len(old)] + o['value']      # the stored path is the display path's tail; replace only that, never an equal substring in a folder name
            elif d.count(old) == 1: nd = d.replace(old, o['value'])
            else: raise EditError('element %d: old link path occurs %d times in the display path and not at its end: refused' % (o['eid'], d.count(old)))
            edits.append((l[2], l[3] - l[2], _u16(nd)))
    if len(edits) < 2: raise EditError('element %d: unexpected link record layout (%d path spans): refused' % (o['eid'], len(edits)))
    ed._rec_edit(o['eid'], edits)
    _pend[o['eid']] = _nv


# one RvtLinkDisplaySettings map (count 1 + one std::pair<ElementId,RvtLinkDisplaySettings> entry), 142 bytes, copied from the Revit 2024 VM result of View.SetLinkOverrides(linkTypeId, ByLinkView + LinkedViewId) on the Autodesk HVAC sample (view record 1363877): key at [4:12], RvtLinkDisplaySettings.m_linkedView at [20:28]
_LINK_OVR_TEMPLATE = bytes.fromhex('01000000e1cf14000000000000000000000000001ae501000000000000000000ffffffffffffffffffffffffffffffff00000000010000000100000000000000010000000100000000000000010000000100000001000000010000000100000001000000010000000100000001000000000000000100000001000000010000000100000001000000000000000000')


def _set_link_load(ed, o):
    """RvtLinkSymbol.m_shouldLoadSource 1 byte (Revit VM: 2024 HVAC and 2026 Structural, unload = IsLoaded True->False, other links unchanged; the TransmissionData DesiredLoadState copy is not needed). 2025 and older years are not VM-verified: refused. Link types with records in several partitions are refused."""
    import struct
    import re as _re, cfb as _cfb
    try: fy = int(_re.search(r'(20[12]\d)', bytes(_cfb.CFB(open(ed.src, 'rb').read()).streams()['BasicFileInfo'].data).decode('utf-16le', 'ignore')).group(1))
    except Exception: raise EditError('link load-state edit refused: cannot read the Revit version of the file')
    if fy not in (2024, 2025, 2026): raise EditError('link load-state edit is only verified on Revit 2024/2025/2026 files (this file is %d): refused' % fy)
    try: log = ed.g.e.trace(o['eid'])[3]
    except (IndexError, KeyError, StopIteration, OverflowError, TypeError, ValueError): raise EditError('element %r does not exist in this file: link load-state edit refused' % (o['eid'],))
    ls = [l for l in log if l[1] == 'RvtLinkSymbol.m_shouldLoadSource']
    if len(ls) != 1 or ls[0][3] - ls[0][2] != 1: raise EditError('element %d is not a link type with a one-byte load flag: refused' % o['eid'])
    try: _parts = {pn for pn, *_ in ed.g.e.m.find(o['eid'])}
    except Exception: _parts = set()
    if len(_parts) > 1 and not os.environ.get('PART'): raise EditError('element %d has records in several partitions: Revit may read a copy this edit does not change: link load-state edit refused' % o['eid'])
    b = _body(ed, o['eid'])
    if b[ls[0][2]] not in (0, 1): raise EditError('element %d: unexpected load flag value %d: refused' % (o['eid'], b[ls[0][2]]))
    if b[ls[0][2]] == (1 if o['value'] else 0): raise EditError('link type %d is already %s: nothing to change (a no-op edit used to rewrite and re-compress the whole partition; refused, file untouched)' % (o['eid'], 'loaded' if o['value'] else 'unloaded'))
    if o['value'] and _link_extents_stubbed(ed, o['eid']): raise EditError('link type %d was unloaded by Revit or by this tool (its extents cache is a stub): reloading it here would leave the link without extents (Revit 2025 VM: even Revit\'s Reload does not rebuild them then); reload it in Revit (Manage Links > Reload). Refused, nothing changed' % o['eid'])
    ed._rec_edit(o['eid'], [(ls[0][2], 1, bytes([1 if o['value'] else 0]))])
    if not o['value'] and fy in (2024, 2025, 2026): _stub_link_extents(ed, o['eid'])


def _link_extents_stubbed(ed, eid):
    """True when the link type's only geometry-cache record is the 2-byte SerializedDummy stub an unload leaves (see _stub_link_extents)"""
    import struct as _st
    g = ed.g; W = g.W; hs = 12 + W
    try: zs = g.locate(eid)['zone']
    except Exception: return False
    if len(zs) != 1 or zs[0][1] != hs + 2: return False
    sd = [k for k, c in enumerate(g.e.m.dec.s.c) if c['name'] == 'SerializedDummy']
    return len(sd) == 1 and bytes(g.bj[zs[0][0] + hs:zs[0][0] + hs + 2]) == _st.pack('<H', sd[0] + 12)


def _stub_link_extents(ed, eid):
    """Revit 2024/2025/2026 unload (c6x-opusfams items 118/120, PATTERNS OPUS-FAMS 46): Revit replaces the link type's geometry-cache (zone) record (a GElement
    holding the link's extents) by a 2-byte SerializedDummy stub (body = its class tag, stamp = Adler32 of the body, chain value kept, next record's chain value = 2). Flipping only the load flag
    left the type reporting the linked model's stale bounding box (VM fresh-session probe); flag + stub: judge1 PASS, bbox null as in Revit's own file.
    The header is left alone (Revit also changes one u16 there; not needed: VM PASS without it). Any other zone shape: refused, nothing changed."""
    import struct as _st, zlib as _zl
    g = ed.g; W = g.W; hs = 12 + W; pt = g.pt
    try: zs = g.locate(eid)['zone']
    except Exception as x: raise EditError('link type %d: geometry cache record not located (%s): link unload refused' % (eid, str(x)[:80]))
    if not zs: return      # no extents cache: nothing stale to clear
    if len(zs) != 1: raise EditError('link type %d has %d geometry cache records (measured: 1): link unload refused' % (eid, len(zs)))
    st, ln = zs[0]; z = bytes(g.bj[st:st + ln])
    if (len(z) != ln or ln < hs + 2 or _st.unpack_from('<I', z, 4 + W + 4)[0] != ln - hs or _st.unpack_from('<I', z, 4 + W)[0] != _zl.adler32(z[4 + W + 8:]) & 0xffffffff
            or int.from_bytes(z[4:4 + W], 'little') != eid or _st.unpack_from('<I', g.bj, st + ln)[0] != ln - hs):
        raise EditError('link type %d: geometry cache record is not the witnessed layout: link unload refused' % eid)
    dec = g.e.m.dec; dec.log = []; dec.trace = True
    try: r, _q = dec.record(g.bj, st, False)
    except Exception as x: raise EditError('link type %d: geometry cache record does not decode (%s): link unload refused' % (eid, str(x)[:80]))
    sd = [k for k, c in enumerate(dec.s.c) if c['name'] == 'SerializedDummy']
    if r.get('class') != 'GElement' or not r.get('complete') or len(sd) != 1: raise EditError('link type %d: geometry cache record is %s (measured: a complete GElement; stub class SerializedDummy %d in the schema): link unload refused' % (eid, r.get('class'), len(sd)))
    body = _st.pack('<H', sd[0] + 12);      # the stub is a SerializedDummy record (tag = class index + 12): 2024 0x0e80, 2025 0x0edd, 2026 0x0f2c in Revit's own unloads
    stub = z[:4 + W] + _st.pack('<II', _zl.adler32(body) & 0xffffffff, len(body)) + body
    g.edits = getattr(g, 'edits', []) + [(st + ln + 0.25, lambda st=st, ln=ln, stub=stub: pt.replace(st, ln + 4, stub + _st.pack('<I', len(body))))]


def _set_link_override(ed, o):
    """View link override 'by linked view': inserts one entry into RvtLinkOverrides.m_displaySettingsMap of a view record (Revit 2024 VM: the only change Revit made to the file is this 142-byte replacement of the map count in the view record). v1 handles the EMPTY map only (refuses a view that already has overrides) and needs the view to have RvtLinkOverrides; the link must be a RvtLinkSymbol/type of the file."""
    import struct
    import re as _re, cfb as _cfb
    if os.environ.get('RVTBALLET_LINKOVR_ANY_YEAR') != '1':
        try: fy = int(_re.search(r'(20[12]\d)', bytes(_cfb.CFB(open(ed.src, 'rb').read()).streams()['BasicFileInfo'].data).decode('utf-16le', 'ignore')).group(1))
        except Exception: raise EditError('link override edit refused: cannot read the Revit version of the file')
        if fy != 2024: raise EditError('link override edit is only verified on Revit 2024 files (this file is %d): refused' % fy)
    if len(_LINK_OVR_TEMPLATE) != 142: raise EditError('internal: override template size')
    for _k in ('eid', 'link', 'linked_view'):
        if type(o.get(_k)) is not int or not 1 <= o[_k] < 2 ** 62: raise EditError('link override: %s must be a positive element id (got %r): refused' % (_k, o.get(_k)))
    if o['link'] not in ed.g.e.m.ids: raise EditError('link element %d does not exist' % o['link'])
    try: _lk = ed.g.e.trace(o['link'])[3]
    except (IndexError, KeyError, StopIteration): raise EditError('link element %d cannot be decoded: link override refused' % o['link'])
    if not any(l[1].startswith('RvtLinkSymbol.') for l in _lk): raise EditError('element %d is not a Revit link type (no RvtLinkSymbol fields): link override refused' % o['link'])
    try: log = ed.g.e.trace(o['eid'])[3]
    except (IndexError, KeyError, StopIteration): raise EditError('element %d does not exist in this file: link override refused' % o['eid'])
    mp = [l for l in log if l[1] == 'RvtLinkOverrides.m_displaySettingsMap']
    if len(mp) != 1: raise EditError('element %d has no RvtLinkOverrides (not a view with link overrides): refused' % o['eid'])
    s, e = mp[0][2], mp[0][3]
    if e - s != 4 or struct.unpack_from('<I', ed.g.bj, s)[0] != 0: raise EditError('element %d already has link display overrides: v1 only fills an empty map; refused' % o['eid'])
    ent = bytearray(_LINK_OVR_TEMPLATE)
    struct.pack_into('<Q', ent, 4, o['link']); struct.pack_into('<Q', ent, 20, o['linked_view'])
    ed._rec_edit(o['eid'], [(s, 4, bytes(ent))])


def _change_type(ed, o):
    """point a FamilyInstance at another FamilySymbol of the SAME family: overwrite FamilyInstance.m_masterSymbolId (8-byte ElementId) in the instance record. Refused unless the instance has that field, the target has FamilySymbol.m_familyId, and both families are equal (a symbol of another family would need a different geometry / host relation)"""
    if os.environ.get('RVTBALLET_CHANGETYPE_RESEARCH') != '1':      # c3x-opusjudge 2026-11-28, VM proof (Revit 2024, Autodesk Structural sample)
        raise EditError('change_type is refused: Revit does not regenerate the instance geometry on open, so a byte-level type change keeps the OLD type geometry '
                        'under the new type name (instance bbox = unedited file, Revit ChangeTypeId twin differs; for non-derived 671837 even with both symbol ids '
                        're-pointed, and joined elements such as a wall foundation are not recomputed). Change the type in Revit; nothing was changed')
    if os.environ.get('RVTBALLET_CHANGETYPE_ANY_YEAR') != '1':      # Revit-verified on 2024/2026 only (VM); other years were never gated
        import re as _re, cfb as _cfb
        try: fy = int(_re.search(r'(20[12]\d)', bytes(_cfb.CFB(open(ed.src, 'rb').read()).streams()['BasicFileInfo'].data).decode('utf-16le', 'ignore')).group(1))
        except Exception: raise EditError('change_type refused: cannot read the Revit version of the file')
        if fy not in (2024, 2026): raise EditError('change_type is only verified on Revit 2024/2026 files (this file is %d): refused' % fy)
    try: cur = _field64(ed, o['eid'], 'FamilyInstance.m_masterSymbolId')
    except (IndexError, KeyError): raise EditError('element %d does not exist in this file: change_type refused' % o['eid'])
    if cur is None: raise EditError('element %d is not a family instance (no FamilyInstance.m_masterSymbolId): change_type refused' % o['eid'])
    try: fam_new = _field64(ed, o['type_eid'], 'FamilySymbol.m_familyId')
    except (IndexError, KeyError): raise EditError('element %d does not exist in this file: change_type refused' % o['type_eid'])
    if fam_new is None: raise EditError('element %d is not a family type (no FamilySymbol.m_familyId): change_type refused' % o['type_eid'])
    fam_old = _field64(ed, cur, 'FamilySymbol.m_familyId')
    if fam_old is None or fam_old != fam_new: raise EditError('type %d belongs to another family than the current type %d of element %d: change_type refused (same-family types only)' % (o['type_eid'], cur, o['eid']))
    if cur == o['type_eid']: raise EditError('element %d already has type %d' % (o['eid'], cur))
    mid = _field64(ed, o['type_eid'], 'FamilySymbol.m_masterId')      # surrogate/derived symbol: Revit API ChangeTypeId refused it (2024 HVAC: 1530089, m_masterId=1379030, empty name)
    if mid is not None and not _noid(mid) and os.environ.get('RVTBALLET_TEST_ALLOW_DERIVED_TYPE') != '1': raise EditError('type %d is a derived symbol of type %d (FamilySymbol.m_masterId set), not a user type: change_type refused (Revit rejects it)' % (o['type_eid'], mid))
    _own = _field64(ed, o['type_eid'], 'FamilySymbol.m_ownerInstanceId')      # c4x-opusyears 194: same in-place target guard as set_type_eid (189); an in-place family's symbol belongs to one instance
    if _own is not None and _own > 0 and not _noid(_own): raise EditError('type %d is the type of an in-place family (owned by instance %d): change_type refused' % (o['type_eid'], _own))
    if os.environ.get('RVTBALLET_CHANGETYPE_NESTED') != '1': _change_type_nested_refuse(ed, o['eid'])      # research bypass only
    sym = _change_type_derived_inst_refuse(ed, o['eid'], cur)
    _change_type_joined_refuse(ed, o['eid'], cur)
    ed.set_field(o['eid'], 'FamilyInstance.m_masterSymbolId', o['type_eid'], fmt='<I' if _field_w(ed, o['eid'], 'FamilyInstance.m_masterSymbolId')[1] == 4 else '<Q')      # 4-byte id slot on 2020-2023
    if sym is not None:      # c3x-opusjudge 2026-11-28 (VM, Structural 2024 671837): a non-derived instance draws its geometry from m_symbolId == the master; rewriting the master alone kept the OLD geometry (Revit bbox = control, twin differs)
        import struct
        ed._rec_edit(o['eid'], [(sym[0], sym[1], struct.pack('<Q' if sym[1] == 8 else '<I', o['type_eid']))])
    _hdr_follow(ed, o['eid'], cur, o['type_eid'], 'change_type')      # c3x-opusjudge 2026-11-23: header m_deletion/m_appearanceParents still named the OLD type (2020 Residential door 147540: 59780 kept after -> 59772); deleting/purging the old type would take the instance with it


def _change_type_derived_inst_refuse(ed, eid, cur):
    """refuse change_type when the instance draws its geometry from a DERIVED symbol (m_symbolId != m_masterSymbolId).
    Revit-made twin (c3x-opusjudge 2026-11-27, Snowdon Structural 2024, ChangeTypeId 588559 588556 -> 589760): Revit sets BOTH
    m_masterSymbolId = 589760 and m_symbolId = a NEW derived FamilySymbol 1028040 of the new type (and swaps 984678 -> 1028040 in the
    header m_deletion / m_appearanceParents). Rewriting only m_masterSymbolId leaves m_symbolId on derived symbol 984678 of the OLD
    type (its record references 588556): the instance keeps the old type's geometry under the new type's name. The VM judge's type-id
    readback cannot see this. Creating the derived symbol is an ADD this op does not do, so refuse."""
    if os.environ.get('RVTBALLET_CHANGETYPE_DERIVED_INST') == '1': return None      # research bypass only
    import struct
    for l in ed.g.e.trace(eid)[3]:
        if l[1].endswith('.m_symbolId') and l[3] - l[2] in (4, 8):
            sid = struct.unpack_from('<Q' if l[3] - l[2] == 8 else '<I', _body(ed, eid), l[2])[0]
            if not _noid(sid) and sid != cur:
                raise EditError('element %d draws its geometry from derived symbol %d of type %d (m_symbolId != m_masterSymbolId); Revit creates a new derived symbol on a type change, this op does not: change_type refused' % (eid, sid, cur))
            return (l[2], l[3] - l[2]) if sid == cur else None      # (offset, width) of m_symbolId: the caller re-points it with the master
    return None


def _hdr_deletion_ids(ed, eid):
    """ids in the header ElementParents.m_deletion list of eid (u32 count + W-byte ids), or None if it cannot be read in the edited partition"""
    import struct
    g = ed.g
    try:
        if g.e.trace(eid)[0] != g.pn: return None
        T = g.template(eid)
    except Exception: return None
    for n, o_, e, v in T['hlog']:
        if n == 'ElementParents.m_deletion' and e - o_ >= 4:
            c = struct.unpack_from('<I', T['hdr'], o_)[0]
            if e - o_ != 4 + c * g.W: return None
            return {int.from_bytes(T['hdr'][o_ + 4 + j * g.W:o_ + 4 + (j + 1) * g.W], 'little', signed=True) for j in range(c)}
    return set()


def _change_type_joined_refuse(ed, eid, cur):
    """refuse change_type when the instance is geometry-joined with another element: both list each other as header deletion parents.
    Revit-made twin (c3x-opusjudge 2026-11-28, Snowdon Structural 2024, ChangeTypeId 671837 671821 -> 677653): Revit also recomputes the
    joined wall foundation 670988 (Volume 282.375 -> 271.772, Area 188.25 -> 181.18); 671837 and 670988 name each other in m_deletion.
    A byte writer cannot regenerate join/cut geometry. An unreadable partner header counts as joined (refuse)."""
    if os.environ.get('RVTBALLET_CHANGETYPE_JOINED') == '1': return      # research bypass only
    mine = _hdr_deletion_ids(ed, eid)
    if mine is None: raise EditError('element %d: its header parent list cannot be read, so geometry joins cannot be ruled out: change_type refused' % eid)
    for x in sorted(mine - {0, eid, cur}):
        try: cls = ed.g.e.trace(x)[2].get('class') or ''
        except Exception: continue      # not an element of this file (e.g. a category id)
        if cls in ('FamilySymbol', 'Level', 'Phase', 'DesignOption', 'Workset', 'SketchPlane', 'View', 'ViewPlan'): continue
        theirs = _hdr_deletion_ids(ed, x)
        if theirs is None or eid in theirs:
            raise EditError('element %d is joined with %s %d (each names the other as a header deletion parent): Revit regenerates the joined geometry on a type change (wall foundation volume in the Revit twin), this op cannot; change_type refused' % (eid, cls, x))


def _roombound_rooms_refuse(ed):
    """refuse a Room Bounding change when the file has rooms / spaces / areas. Strict VM twin (c7x j131, Autodesk 2020 Residential, wall 146475
    Yes -> No; explained by c3x-opusjudge 2026-11-28): Revit's own edit recomputes the rooms the wall bounded (Room 159906 Area 74.41 -> 0,
    Room 194972 Area 1220.37 -> 0, perimeter and volume too); our byte write leaves them at the old values, a semantically wrong file that
    opens clean. An unreadable census counts as 'has rooms' (refuse)."""
    if os.environ.get('RVTBALLET_ROOMBOUND_WITH_ROOMS') == '1': return      # research bypass only
    from . import fastquery as _fq
    n = 0
    for c in ('Room', 'Space'):      # Areas are bounded by area boundary lines, not by Room Bounding (Revit pair on Structural 2024 wall 585072: only that byte changed; 7 Areas in that file)
        try: n += len(_fq.collect(ed.src, cls=c, names=False))
        except ValueError as x:
            if 'no schema class matches' in str(x): continue
            raise EditError('set_room_bounding refused: cannot count the rooms of this file (%s); nothing was changed' % x)
        except Exception as x: raise EditError('set_room_bounding refused: cannot count the rooms of this file (%s); nothing was changed' % x)
    if n: raise EditError('this file has %d room/space element(s): Revit recomputes their boundaries, area and volume when Room Bounding changes, a byte write leaves them stale; change Room Bounding in Revit. Nothing was changed' % n)


def _delete_roombounding_refuse(ed, eid, cls):
    """refuse deleting a room-bounding element (HostObj.m_roomBounding = 1) in a file with rooms or spaces: Revit recomputes the rooms it
    bounded (same mechanism as the Room Bounding toggle, strict VM twin c7x j131: bounded room areas 74.41 / 1220.37 -> 0); a byte delete
    would leave them at the old area. Not reachable on the 2024 Autodesk samples today (the files with rooms are 2020-2023, where wall delete
    is year-gated); this keeps the gap closed when years are enabled (c3x-opusjudge 2026-11-28)."""
    if os.environ.get('RVTBALLET_DELETE_ROOMBOUNDING') == '1': return      # research bypass only
    if cls == 'FamilyInstance':      # c7x-opusmoves q91: column Room Bounding (instance param, default Yes) is not read: fail closed in files with rooms/spaces
        _k = _fi_category(ed, eid)
        if _k is None or _k in ROOMBOUND_FI_CATS:
            try: _roombound_rooms_refuse(ed)
            except EditError as e:
                raise EditError('element %d (%s) may bound rooms (Room Bounding of columns is not read) and %s' % (eid, ROOMBOUND_FI_CATS.get(_k, 'unknown category'), str(e).replace('when Room Bounding changes', 'when a bounding element is deleted').replace('change Room Bounding in Revit', 'delete it in Revit')))
        return
    try:
        log = ed.g.e.trace(eid)[3]
        f = [l for l in log if l[1] == 'HostObj.m_roomBounding']
        if not f: return
        if len(f) != 1 or f[0][3] - f[0][2] != 1: raise ValueError('m_roomBounding is not one byte')
        if _body(ed, eid)[f[0][2]] == 0: return
    except Exception as x:      # c4x-opusyears 168: fail closed (was: an untraceable element skipped the check), but only when the file has rooms
        try: _roombound_rooms_refuse(ed)
        except EditError as e: raise EditError('element %d (%s): cannot read whether it bounds rooms (%s) and %s' % (eid, cls, str(x)[:60], e))
        return
    try: _roombound_rooms_refuse(ed)
    except EditError as e:
        raise EditError('element %d (%s) bounds rooms and %s' % (eid, cls, str(e).replace('Revit recomputes their boundaries, area and volume when Room Bounding changes', 'Revit recomputes their boundaries, area and volume when a bounding element is deleted').replace('change Room Bounding in Revit', 'delete it in Revit')))


ROOMBOUND_MOVE_CLASSES = ('SWall', 'Floor', 'ProfileRoof', 'ExtrusionRoof', 'Ceiling')      # HostObj subclasses carrying HostObj.m_roomBounding
ROOMBOUND_FI_CATS = {-2000100: 'column', -2001330: 'structural column'}      # c7x-opusmoves q91: family categories with an instance Room Bounding parameter


def _room_member_refuse(ed, o, verb):
    """c7x-opusmoves q98: a FamilyInstance stores the room / space it stands in (FamInstDesignPropertyManager.m_idRoom / m_idSpace). Revit
    reassigns it when the instance moves: VM twin c7firm20 (Autodesk 2020 Residential FI 152547 moved onto room 159925's point) rewrote the
    stored m_idRoom 159931 -> 159925. The writer does not know room geometry, so a byte move would leave the old room (room schedules and
    'Room' parameter wrong, file opens clean). Refused when either id names an element; fail closed when the field cannot be read."""
    if os.environ.get('RVTBALLET_MOVE_ROOMMEMBER') == '1': return      # research bypass only
    if verb == 'move' and 'dx' in o and os.environ.get('RVTBALLET_SOLVER_MEMBERSHIP') == '1':      # c5x-opussolvergeom: solver rule G1/G1B (opt-in until the VM judge passes)
        _solver_membership(ed, o); return
    try:
        T = ed.g.e.trace(o['eid'])
        if T[2].get('class') != 'FamilyInstance': return
        hit = []
        for l in T[3]:
            n = str(l[1])
            if n.endswith(('.m_idRoom', '.m_idSpace')) and l[3] - l[2] in (4, 8):
                import struct
                v = struct.unpack_from('<Q' if l[3] - l[2] == 8 else '<I', _body(ed, o['eid']), l[2])[0]
                if not _noid(v): hit.append('%s %d' % ('room' if n.endswith('m_idRoom') else 'space', v))
    except Exception as x:
        raise EditError('element %d: cannot read its stored room/space membership (%s): %s refused, nothing was changed' % (o['eid'], str(x)[:80], verb))
    if hit: raise EditError('element %d stores its room/space (%s): Revit reassigns it when the instance is %s into another room, the writer cannot (no room geometry), so the stored room would go stale; %s refused, nothing was changed; %s it in Revit' % (o['eid'], ', '.join(hit), 'moved' if verb == 'move' else 'rotated', verb, verb))


G0_FI_ZONE_TRANSLATE = ('GRep.m_bBox', 'GRep.m_tightbBox', 'Trf.m_or', 'GPoint.m_coord')      # solver rule G0 (learned, solver/spatial_learn.py): 6 of 6 FamilyInstance Revit move twins translate these zone fields by d (GPoint.m_coord: 1 twin has it)


def _solver_membership(ed, o):
    """c5x-opussolvergeom: room/space membership of a moved FamilyInstance computed as Revit regenerates it (solver/spatial.py rule G1:
    stored last-phase plan topology, 3D room extents, per-instance self-check; G1B: header deletion list). Same room -> nothing to change;
    room -> other room -> the record m_idRoom/m_idSpace and the header deletion entry go into the move's change-set (rvtedit _derived);
    anything the solver cannot decide -> EditError with its reason (nothing changed)."""
    import struct, sys as _s
    _sd = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'solver')
    if _sd not in _s.path: _s.path.insert(0, _sd)
    import spatial, rvt_xcache
    eid = o['eid']
    try:
        T = ed.g.e.trace(eid)
        if T[2].get('class') != 'FamilyInstance': return
        S = ed.__dict__.get('_spatial')
        if S is None: S = ed.__dict__['_spatial'] = spatial.Spatial(ed.src, X=rvt_xcache.get_x_ro(ed.src))
        p = S.fi_point(eid)
        ch = spatial.membership_change(S, eid, (p[0] + float(o['dx']), p[1] + float(o['dy']), p[2] + float(o.get('dz') or 0.0)))
        if os.environ.get('RVTBALLET_SOLVER_G0') == '1': ed.__dict__.setdefault('_g0zone', {})[eid] = G0_FI_ZONE_TRANSLATE
        if not ch: return
        G = ed.g.template(eid)
        dl = [bytes(G['hdr'][a:b]) for n, a, b, v in G['hlog'] if n == 'ElementParents.m_deletion']
        rl = [b - a for n, a, b, v in G['log'] if n == 'FamInstDesignPropertyManager.m_idRoom']
        if len(dl) != 1 or len(rl) != 1: raise spatial.Refusal('header deletion list / m_idRoom field not found exactly once')
        ed.__dict__.setdefault('_derived', {})[eid] = spatial.membership_patches(S, eid, ch, rl[0], dl[0])
    except spatial.Refusal as x:
        raise EditError('element %d: %s; move refused, nothing was changed' % (eid, x))
    except EditError: raise
    except Exception as x:
        raise EditError('element %d: room/space membership solver failed (%s): move refused, nothing was changed' % (eid, str(x)[:120]))


def _col_attach_refuse(ed, o, verb):
    """c2x-opusmoves q75: a column whose top/base is attached to a roof/floor/beam (Revit ColumnAttachment) stores an attachment cell in
    m_cellList with m_targetId (the host), m_baseOrTop, m_cutStyle, m_attachOffset, its own copy of the instance origin (m_instOrigin) and a
    bbox, and Revit re-extends the column to the host surface at the new position. Revit twin pair c2colC24 (free column, move accepted) /
    c2colD24 (same column, top attached to roof 301556): a byte move left the cell origin and extent stale. Refused when any m_targetId of the
    element names an element; fail closed when the field cannot be read."""
    try:
        T = ed.g.e.trace(o['eid'])
        if T[2].get('class') != 'FamilyInstance': return
        hit = []
        for l in T[3]:
            if str(l[1]).endswith('m_targetId') and l[3] - l[2] in (4, 8):
                import struct
                v = struct.unpack_from('<Q' if l[3] - l[2] == 8 else '<I', _body(ed, o['eid']), l[2])[0]
                if not _noid(v): hit.append(v)
    except Exception as x:
        raise EditError('element %d: cannot read its column attachments (%s): %s refused, nothing was changed' % (o['eid'], str(x)[:80], verb))
    if hit: raise EditError('element %d is attached to %s (ColumnAttachment, m_targetId): Revit re-extends an attached column to its host at the new position and rewrites the attachment cell (own origin copy, extent); the writer cannot, so the column would go stale; %s refused, nothing was changed; detach it or %s it in Revit' % (o['eid'], sorted(set(hit)), verb, verb))

ROOMCLEAR_MARGIN_FT = 1.0      # c1x-rvtmove 2026-12-05: a column whose old AND new XY box stay this far outside every room/space XY box cannot change a room boundary


def _column_clear_of_rooms(ed, o):
    """True only when it is PROVEN that moving column o by (dx, dy) cannot touch any room or space: the column bbox (before and after the move,
    XY) is disjoint from the bbox of every Room/Space/Area element by ROOMCLEAR_MARGIN_FT; a room with an unreadable bbox counts as near.
    Move and rotate (rotate: box grown by its diagonal). Any doubt returns False and the caller refuses as before."""
    try:
        if os.environ.get('RVTBALLET_COLUMN_CLEAR_OF_ROOMS') != '1': return False      # opt-in until a Revit VM PASS exists (2024 cols2 judge FAIL: that lab scene's cached column geometry is stale, control already differs from its stored origin)
        if o.get('op') not in ('move', 'rotate'): return False
        import numpy as np
        from . import fastquery as _fq
        z = _fq.scan(ed.src, want_elements=True)['arrays']
        ids = z['id']; cn = [str(x) for x in z['cls_names']]; cls = z['cls']; bb = z['bbox']
        idx = np.where(ids == o['eid'])[0]
        if len(idx) != 1: return False
        b = [float(v) for v in bb[idx[0]]]
        if any(v != v for v in b): return False
        if o['op'] == 'rotate':      # any rotation about any pivot stays inside the box grown by its diagonal on every side (pivot is on/in the instance)
            g = ((b[3] - b[0]) ** 2 + (b[4] - b[1]) ** 2) ** 0.5
            boxes = [(b[0] - g, b[1] - g, b[3] + g, b[4] + g)]
        else:
            dx, dy = float(o['dx']), float(o['dy'])
            boxes = [(b[0], b[1], b[3], b[4]), (b[0] + dx, b[1] + dy, b[3] + dx, b[4] + dy)]
        m = ROOMCLEAR_MARGIN_FT
        for i in range(len(ids)):
            k = int(cls[i])
            if k == 65535 or cn[k] not in ('RoomElem', 'Room', 'SpaceElem', 'Space', 'MEPSpace', 'AreaElem', 'Area'): continue
            r = [float(v) for v in bb[i]]
            if any(v != v for v in r): return False
            for (x0, y0, x1, y1) in boxes:
                if not (x1 + m < r[0] or x0 - m > r[3] or y1 + m < r[1] or y0 - m > r[4]): return False
        return True
    except Exception:
        return False


def _move_roombounding_refuse(ed, o, verb):
    """c7x-opusmoves q74: refuse moving/rotating a room-bounding WALL (HostObj.m_roomBounding = 1) in a file with rooms or spaces. Revit
    recomputes the boundary, area and volume of the rooms the wall bounds when it moves (same mechanism as the Room Bounding toggle, VM twin
    c7x j131: bounded areas changed); a byte move leaves them stale (semantically wrong, opens clean). Fail closed: an unreadable flag counts
    as bounding. Floors/roofs/ceilings (q92) bound room volume: same refusal (ROOMBOUND_MOVE_CLASSES). The VM-PASS wall moves are on files
    with 0 rooms/spaces (Facades/Structural 2024-2026), which stay accepted."""
    _room_member_refuse(ed, o, verb)      # q98
    if os.environ.get('RVTBALLET_MOVE_ROOMBOUNDING') == '1': return      # research bypass only
    _c = ed.g.e.trace(o['eid'])[2].get('class')
    if _c == 'RvtLinkInstance':      # q96: a room-bounding link (RvtLinkInstance.m_isRoomBounding) bounds host rooms/spaces with its walls; moving it changes them in Revit
        try:
            f = [l for l in ed.g.e.trace(o['eid'])[3] if l[1] == 'RvtLinkInstance.m_isRoomBounding']
            if len(f) != 1 or f[0][3] - f[0][2] != 1: raise ValueError('m_isRoomBounding is not one byte')
            if _body(ed, o['eid'])[f[0][2]] == 0: return
            why = 'is room-bounding (m_isRoomBounding = 1)'
        except Exception as x: why = 'cannot be read as non room-bounding (%s)' % str(x)[:60]
        try: _roombound_rooms_refuse(ed)
        except EditError as e:
            raise EditError('link instance %d %s and %s' % (o['eid'], why, str(e).replace('when Room Bounding changes', 'when a bounding link is %s' % ('moved' if verb == 'move' else 'rotated')).replace('change Room Bounding in Revit', '%s it in Revit' % verb)))
        return
    if _c == 'FamilyInstance':      # q91: columns carry an instance Room Bounding param (default Yes) the writer cannot read yet: fail closed in files with rooms/spaces
        _k = _fi_category(ed, o['eid'])
        if _k is None or _k in ROOMBOUND_FI_CATS:
            if _column_clear_of_rooms(ed, o): return      # c1x-rvtmove: proven clear of every room/space box at both positions
            try: _roombound_rooms_refuse(ed)
            except EditError as e:
                raise EditError('element %d (%s) may bound rooms (Room Bounding of columns is not read) and %s' % (o['eid'], ROOMBOUND_FI_CATS.get(_k, 'unknown category'), str(e).replace('when Room Bounding changes', 'when a bounding element is %s' % ('moved' if verb == 'move' else 'rotated')).replace('change Room Bounding in Revit', '%s it in Revit' % verb)))
        return
    if _c not in ROOMBOUND_MOVE_CLASSES: return      # q92: floors/roofs/ceilings bound room VOLUME (room height up to a roof/floor above); a horizontal move changes it in Revit, the byte move does not
    try:
        _delete_roombounding_refuse(ed, o['eid'], _c)
    except EditError as e:
        raise EditError(str(e).replace('a bounding element is deleted', 'a bounding element is %s' % ('moved' if verb == 'move' else 'rotated')).replace('delete it in Revit', '%s it in Revit' % verb))


def _rtf_set_text(rtf, text):
    """pure: replace the one run of a plain RTF note; ValueError when it is not plain (more than one \\fsN run or paragraph) or the text is unchanged. \\par must not be followed by a letter (\\pard, \\pardirnatural are paragraph-reset words, not paragraph ends)."""
    import re
    P = rb'\\par(?![a-zA-Z])'
    runs = re.findall(rb'\\fs\d+ ', rtf); npar = len(re.findall(P, rtf))
    if len(runs) != 1 or npar != 1: raise ValueError('formatted or multi-run note (%d runs, %d paragraphs), only plain single-run notes are verified' % (len(runs), npar))
    mt = re.search(rb'\\fs\d+ (.*?)' + P, rtf, re.S)
    esc = ''.join('\\' + c if c in '\\{}' else (c if ord(c) < 128 else "\\'%02x" % ord(c.encode('cp1252'))) for c in text).encode('ascii')
    if esc == mt.group(1): raise ValueError('the text is already that value')
    return rtf[:mt.start(1)] + esc + rtf[mt.end(1):]


def _set_text(ed, o):
    """TextNote text content: replace the single run of the saved RTF stream (RtfData.m_arrRtfStream, u32 length + bytes) in place, as the VM-verified lab prototype did (2024/2025/2026 HVAC, RTF 230 -> 279 B). Only plain notes (exactly one \\fsN run and one \\par) are accepted; widths and the outline are not touched (Revit re-lays the note out on open)."""
    import struct, re
    try: log = ed.g.e.trace(o['eid'])[3]
    except (IndexError, KeyError): raise EditError('element %d does not exist in this file: set_text refused' % o['eid'])
    try: _grp_refuse(ed, o)      # c2x-rvtquery item 97: a grouped / design-option / array note must not diverge from its other instances (same rule as move; the in-place save refuses it too, this covers Save As and apply_full callers)
    except EditError as x: raise EditError(str(x).replace('moving or rotating one member alone', 'editing the text of one member alone').replace('moving or rotating a design-option element', 'editing a design-option element').replace('so the move is refused', 'so the edit is refused'))
    f = [l for l in log if l[1] == 'RtfData.m_arrRtfStream']
    if len(f) != 1: raise EditError('element %d is not a TextNote with one RTF stream: set_text refused' % o['eid'])
    a, b = f[0][2], f[0][3]; B = _body(ed, o['eid'])
    if struct.unpack_from('<I', B, a)[0] != b - a - 4: raise EditError('element %d: RTF stream length prefix does not match its field: set_text refused' % o['eid'])
    rtf = bytes(B[a + 4:b])
    try: new = _rtf_set_text(rtf, o['value'])
    except ValueError as x: raise EditError('element %d: %s: set_text refused' % (o['eid'], x))
    ed._rec_edit(o['eid'], [(a, b - a, struct.pack('<I', len(new)) + new)])


def _set_room_bounding(ed, o):
    """Room Bounding yes/no on a host object (wall/floor/...): one byte HostObj.m_roomBounding (paired Revit experiment, Structural 2024 wall: 01 -> 00, only that byte plus regenerated caches changed). Refused unless the field is exactly 1 byte holding 0 or 1."""
    try: log = ed.g.e.trace(o['eid'])[3]
    except (IndexError, KeyError): raise EditError('element %d does not exist in this file: set_room_bounding refused' % o['eid'])
    _roombound_rooms_refuse(ed)
    f = [l for l in log if l[1] == 'HostObj.m_roomBounding']
    if len(f) != 1 or f[0][3] - f[0][2] != 1: raise EditError('element %d has no single-byte HostObj.m_roomBounding: refused' % o['eid'])
    cur = _body(ed, o['eid'])[f[0][2]]
    if cur not in (0, 1): raise EditError('element %d: m_roomBounding holds %d (not 0/1): refused' % (o['eid'], cur))
    if cur == int(o['value']): raise EditError('element %d: Room Bounding is already %s' % (o['eid'], bool(cur)))
    ed.set_field(o['eid'], 'HostObj.m_roomBounding', int(o['value']), fmt='<B')


def _move_datum(ed, o):
    """Level / Grid move: the datum's position is Plane.m_origin (stored twice in the element record; DatumPlane.m_freeEnd/m_bubbleEnd are constant defaults, measured on Autodesk HVAC 2024).
    Level: only dz (a level is a horizontal plane; in-plane shifts are refused). Grid: only the component along the plane normal (shifting a grid along its own line changes extents that are not rewritten here: refused)."""
    import struct, math
    g = ed.g; log = g.e.trace(o['eid'])[3]
    org = [l for l in log if l[1] == 'Plane.m_origin' and l[3] - l[2] == 24]
    xv = [l for l in log if l[1] == 'Plane.m_xVec' and l[3] - l[2] == 24]; yv = [l for l in log if l[1] == 'Plane.m_yVec' and l[3] - l[2] == 24]
    if len(org) != 2 or len(xv) != 2 or len(yv) != 2: raise NotImplementedError('class datum: unexpected Plane layout (%d origins)' % len(org))
    B = _body(ed, o['eid']); x = struct.unpack_from('<3d', B, xv[0][2]); y = struct.unpack_from('<3d', B, yv[0][2])
    n = (x[1] * y[2] - x[2] * y[1], x[2] * y[0] - x[0] * y[2], x[0] * y[1] - x[1] * y[0]); L = math.sqrt(sum(c * c for c in n))
    if not 0.999 < L < 1.001: raise NotImplementedError('class datum: plane axes are not orthonormal')
    n = tuple(c / L for c in n); d = (o['dx'], o['dy'], o['dz']); dn = sum(d[i] * n[i] for i in range(3))
    inplane = math.sqrt(max(0.0, sum(c * c for c in d) - dn * dn))
    if inplane > 1e-9: raise EditError('element %d: only a move perpendicular to the %s (along its normal) is supported; the in-plane part (%.6g) was refused' % (o['eid'], 'level plane' if o['cls'] == 'Level' else 'grid plane', inplane))
    if o['cls'] == 'Level':      # c1x-opusmoves 2026-11-22: Revit-made Level.Elevation +1 (twin elvl26, Structural 2026 level 329) rewrites 177 other records: every wall/floor/instance/curve/room naming the level in m_assocLevelId or m_upToLevelId plus their joined/hosted neighbours; this writer moves the level planes only, so refuse a level that elements are placed on
        on = _placed_on_level(ed, o['eid'])
        if on: raise EditError('level %d: %d element(s) are placed on or constrained to it (first %s); Revit moves them with the level, this writer would leave them at the old height, so the move is refused; nothing changed' % (o['eid'], len(on), on[:4]))
    if o['cls'] == 'Grid':       # opusmoves 2026-11-22: Revit-made Grid move +1 ft (twin grid_mv, house3 2024, grid 301556) rewrites the 6 columns that name the grid in a constraint m_geomRef (m_instOrigin + Trf +dx); GCSTracker and the dimension keep their bytes. This writer moves the grid planes only, so refuse a grid that other elements reference
        _sb = _grid_scope_boxes(ed, o['eid'])      # c7x-opusmoves queue 72: a grid whose extents follow a scope box (own record names a VolumeOfInterest) is clipped/re-extended by Revit when moved; this writer only shifts the planes, so refuse (no Revit twin of a ref-free scoped grid in the corpus)
        if _sb: raise EditError('grid %d: its extents are controlled by scope box %s (VolumeOfInterest); Revit recomputes a scoped grid when it moves, this writer would not, so the move is refused; nothing changed' % (o['eid'], _sb[0]))
        dep = _grid_dependents(ed, o['eid']) + _grid_attached_instances(ed)      # A68 2026-12-04: the gate refused a perpendicular move of synthetic 2024 writer_grids1 grid 301592 ('differences outside the declared edit', column 301563): the column names no grid by EID, it carries m_attachToGrid [1,1] (position follows the grid intersections), so any attached instance blocks a grid move (conservative; Revit twin grid_mv rewrote such columns)
        if dep: raise EditError('grid %d: %d element(s) reference it (first %s); Revit moves elements constrained to a grid with it, this writer would leave them behind, so the move is refused; nothing changed' % (o['eid'], len(dep), dep[:4]))
    sh = tuple(dn * c for c in n); edits = []
    for l in org:
        v = struct.unpack_from('<3d', B, l[2]); edits.append((l[2], 24, struct.pack('<3d', *(v[i] + sh[i] for i in range(3)))))
    ed._rec_edit(o['eid'], edits)


def _placed_on_level(ed, lvl):
    """ids of records that name Level lvl in m_assocLevelId / m_upToLevelId (elements Revit rewrites when the level moves; views and settings use other fields and stay unchanged, twin elvl26), plus the records (sketches, curves) that use a SketchPlane whose m_datumPlaneId is the level: Revit twin level_house3_2607 (judge1 2026-12-04) also rewrites the VarSketch/CurveElem of such a plane, which this writer leaves. A SketchPlane that nothing uses (house3 5855, 5877, 5913: judge1 PASS) does not count."""
    import rvt_xcache, re as _re
    pat = _re.compile(r"'m_(?:assocLevelId|upToLevelId)': EID\(%d\)" % int(lvl)); dpat = _re.compile(r"'m_datumPlaneId': EID\(%d\)" % int(lvl))
    recs = rvt_xcache.get_x(ed.src)['recs']
    out = {int(k[0]) for k, r in recs.items() if int(k[0]) != int(lvl) and pat.search(str(r.get('fields')))}
    fpat = _re.compile(r"'m_(?:elemId|analyticalTopPlaneId)': EID\(%d\)" % int(lvl))      # FamilyInstance constraint refs found by the save gate on 4 synthetic 2024 scenes (campus3 2607/301597, house2 301604, office6 301606: gate 422 'differences outside the declared edit' = the instance records); judged-PASS levels have none
    out |= {int(k[0]) for k, r in recs.items() if str(k[1]) == 'FamilyInstance' and fpat.search(str(r.get('fields')))}
    planes = {int(k[0]) for k, r in recs.items() if str(k[1]) == 'SketchPlane' and dpat.search(str(r.get('fields')))}
    if planes:
        ppat = _re.compile(r"'m_sketchPlaneId': EID\((%s)\)" % '|'.join(str(i) for i in sorted(planes)))
        out |= {int(k[0]) for k, r in recs.items() if int(k[0]) not in planes and ppat.search(str(r.get('fields')))}
    return sorted(out)


def _grid_scope_boxes(ed, grid):
    """ids of VolumeOfInterest (scope box) records named by EID in Grid grid's own record"""
    import rvt_xcache, re as _re
    recs = rvt_xcache.get_x(ed.src)['recs']; cls = {int(k[0]): str(k[1]) for k in recs}
    own = [r for k, r in recs.items() if int(k[0]) == int(grid)]
    ids = {int(m) for r in own for m in _re.findall(r"EID\((\d+)\)", str(r.get('fields')))}
    return sorted(i for i in ids if cls.get(i) == 'VolumeOfInterest')


def _grid_attached_instances(ed):
    """(id, class) of FamilyInstance records whose m_attachToGrid holds a nonzero flag (position follows the grid intersections)"""
    import rvt_xcache, re as _re
    out = []
    for k, r in rvt_xcache.get_x(ed.src)['recs'].items():
        if str(k[1]) != 'FamilyInstance': continue
        m = _re.search(r"'m_attachToGrid': \[([0-9, ]+)\]", str(r.get('fields')))
        if m and any(int(x) for x in m.group(1).replace(' ', '').split(',') if x): out.append((int(k[0]), 'FamilyInstance'))
    return sorted(out)


def _grid_dependents(ed, grid):
    """(id, class) of records naming Grid grid by EID except the GCSTracker and dimensions (twin grid_mv: Revit leaves those byte-equal and rewrites the referencing columns)"""
    import rvt_xcache, re as _re
    pat = _re.compile(r"EID\(%d\)" % int(grid))
    # c2x-rvtdiff 2026-11-26: Arch_Link 2022 twin (grid 315718, +1 ft x): Revit ALSO rewrites the GCSTracker when it holds nonzero GridIntRef entries (m_gridIntRefType 1/2 seen, per-grid offset maps and distances, GridIntersection.m_x); the writer leaves that cache stale, so such a GCSTracker counts as a dependent. house3 2024 GCSTracker has only type-0 entries and stays byte-equal in its twin.
    def _dep(k, r):
        f = str(r.get('fields'))
        if int(k[0]) == int(grid) or 'Dim' in str(k[1]) or not pat.search(f): return False
        return str(k[1]) != 'GCSTracker' or bool(__import__('re').search(r"'m_gridIntRefType': [1-9]", f))
    return sorted((int(k[0]), str(k[1])) for k, r in rvt_xcache.get_x(ed.src)['recs'].items() if _dep(k, r))


def _move_viewport(ed, o):
    """Viewport (a view placed on a sheet): the placement is Viewport.m_offset (sheet coordinates, ft) and the label origin Viewport.m_labelOrigin moves with it. Measured in the Revit 2024 VM (Snowdon Structural, API SetBoxCenter +0.25,+0.125): exactly these two fields shifted by (dx,dy,0), nothing else of the Viewport/Viewer/sheet records changed. Opt-in (RVTBALLET_ENABLE_VIEWPORTMOVE=1) until our own output is VM-verified."""
    import struct
    if o['dz']: raise EditError('element %d: a viewport moves in the sheet plane only (dz must be 0)' % o['eid'])
    _own = _field64(ed, o['eid'], 'Element.m_ownerDBViewId')      # c2x-rvtdiff 2026-11-27: rst_basic 2021 196654 is a DEFAULT Viewport record (no owner view, m_scale 0, zero placement); Revit's SetBoxCenter says 'not on a sheet'. The move was accepted and wrote a meaningless shift. A placed viewport is owned by its sheet view
    if _own is None or _noid(_own): raise EditError('element %d: a Viewport record that is not placed on a sheet (no owner view); nothing was changed' % o['eid'])
    log = ed.g.e.trace(o['eid'])[3]; B = _body(ed, o['eid']); edits = []
    _sc = [l for l in log if l[1] == 'Viewport.m_scale' and l[3] - l[2] == 8]      # c2x-rvtdiff 2026-11-27: rst_advanced 2021 272867/272862 have an owner view but m_scale 0 and zero offset; Revit GetBoxCenter throws on them (judge1 readback blind), they are not real placements
    if len(_sc) != 1 or not struct.unpack_from('<d', B, _sc[0][2])[0] > 0: raise EditError('element %d: a Viewport record with no scale (placeholder, not a placed view); nothing was changed' % o['eid'])
    for nm in ('Viewport.m_offset', 'Viewport.m_labelOrigin'):
        f = [l for l in log if l[1] == nm and l[3] - l[2] == 24]
        if len(f) != 1: raise EditError('element %d: unexpected Viewport layout (%d x %s), move refused' % (o['eid'], len(f), nm))
        v = struct.unpack_from('<3d', B, f[0][2]); edits.append((f[0][2], 24, struct.pack('<3d', v[0] + o['dx'], v[1] + o['dy'], v[2])))
    ed._rec_edit(o['eid'], edits)


STAIR_CLASSES = frozenset({'StairsElement', 'StairsRun', 'StairsTriserSymbol', 'StairsSupport', 'BaseRailing', 'BaseRailingSym', 'VarSketch', 'CurveElem', 'TopRail', 'ContinuousRailSymbol', 'Path3d', 'ProfileRefPlane'})
STAIR_BENIGN = frozenset({'StairsPathElement', 'PostedWarningElem', 'RefPlane', 'SketchPlane'})      # unchanged in the Revit twin (stair sketch planes keep their level plane)      # dependents Revit leaves untouched in the stair move twin


def _move_stair(ed, o):
    """Stair move by rule (opt-in RVTBALLET_ENABLE_STAIRMOVE=1, plan moves only; VM judge1 PASS on 2024 and 2026 synthetic scenes, 2025 not run; 4-byte-id years refused), c6x-rvtwrite item 19. Learnt from the Revit twin (synthetic 2024 house scene,
    stair 301941 +1 x and +1 y): 23 elements change numerically and the partition keeps its size: the stair, its runs, supports, railings (+ their symbols, sketches,
    model lines, top rails, rail paths, profile ref planes). Per element GLine.m_origin, Plane.m_origin, Trf.m_or, ProfileRefPlane.m_attachmentPoint +d, VarParam.m_val +d (odd
    occurrence x, even y), the header Outline.m_minmax and the geometry-cache zone records (GRep bBox/tightbBox, Plane/GLine origins) +d. VM: x, y, (1,1) and (-2.5,1.25) all
    judge1 PASS with the strict Revit twin identical. Refused for dz, other years, anything outside the witnessed classes or with dependents of an unwitnessed class."""
    import re as _re, struct as _st, zlib as _zl
    eid = o['eid']; g = ed.g; W = g.W
    if o['dz']: raise EditError('stair %d: only a plan move (dz 0) is witnessed; refused, nothing changed' % eid)
    if W != 8: raise EditError('stair %d: the move rule is Revit-verified on Revit 2024 and 2026 files (8-byte ids); this file uses 4-byte ids; refused, nothing changed' % eid)
    cls = lambda e: g.e.trace(e)[2].get('class')
    ids = lambda e: {int(x) for l in g.e.trace(e)[3] if l[1] == 'ElementId.m_id' for x in _re.findall(r'(\d+)', str(l[4]))[-1:] if int(x) < 2 ** 40}
    S = {eid}; todo = [eid]
    while todo:
        e = todo.pop()
        for n in set(ids(e)) | set(ed.dependents(e)):
            try: c = cls(n)
            except Exception: continue
            if c in STAIR_CLASSES:
                if n not in S: S.add(n); todo.append(n)
            elif n in set(ed.dependents(e)) and c not in STAIR_BENIGN and not (c == 'FamilyInstance' and _fi_category(ed, n) == -2000127): raise EditError('stair %d: element %d (class %s) depends on the stair; its update is not witnessed; refused, nothing changed' % (eid, n, c))
    for e in S:
        if g.e.trace(e)[0] != g.pn: raise EditError('stair %d: element %d lives in another partition; refused, nothing changed' % (eid, e))
        if e in getattr(ed, 'ex_hdr', {}): raise EditError('stair %d: element %d header already rewritten in this save; refused, nothing changed' % (eid, e))
    d = (o['dx'], o['dy'], 0.0); plan = []; hdrs = []
    for e in sorted(S):
        B = _body(ed, e); runs = []; vp = 0
        for l in g.e.trace(e)[3]:
            if l[1] in ('GLine.m_origin', 'Plane.m_origin', 'Trf.m_or', 'ProfileRefPlane.m_attachmentPoint') and l[3] - l[2] == 24:
                runs.append((l[2], 24, _st.pack('<3d', *[a + b for a, b in zip(_st.unpack_from('<3d', B, l[2]), d)])))
            elif l[1] == 'VarParam.m_val' and l[3] - l[2] == 8:
                vp += 1; ax = 0 if vp % 2 == 1 else 1
                if d[ax]: runs.append((l[2], 8, _st.pack('<d', _st.unpack_from('<d', B, l[2])[0] + d[ax])))
        plan.append((e, runs))
        T = g.template(e); h = bytearray(T['hdr']); f = [(a, b) for n, a, b, v in T['hlog'] if n == 'Outline.m_minmax' and b - a == 48]
        if len(f) == 1:
            v = _st.unpack_from('<6d', h, f[0][0]); _st.pack_into('<6d', h, f[0][0], *[x + d[i % 3] for i, x in enumerate(v)]); hdrs.append((e, bytes(h)))
    zones = []; hs = 12 + W
    for e in sorted(S):
        for st, ln in g.locate(e)['zone']:
            z = bytearray(g.bj[st:st + ln])
            if _st.unpack_from('<I', z, 4 + W + 4)[0] != ln - hs or _st.unpack_from('<I', z, 4 + W)[0] != _zl.adler32(bytes(z[4 + W + 8:])) & 0xffffffff: raise EditError('stair %d: zone record of %d is not the witnessed layout; refused, nothing changed' % (eid, e))
            dec = g.e.m.dec; dec.log = []; dec.trace = True
            try: dec.record(g.bj, st, False)
            except Exception as x: raise EditError('stair %d: zone record of %d does not decode (%s); refused, nothing changed' % (eid, e, str(x)[:80]))
            n = 0
            for l in dec.log:
                q = l[2] - st
                if l[1] in ('GRep.m_bBox', 'GRep.m_tightbBox') and l[3] - l[2] == 48:
                    v = _st.unpack_from('<6d', z, q); _st.pack_into('<6d', z, q, *[x + d[i % 3] for i, x in enumerate(v)]); n += 1
                elif l[1] in ('Plane.m_origin', 'GLine.m_origin') and l[3] - l[2] == 24:
                    v = _st.unpack_from('<3d', z, q); _st.pack_into('<3d', z, q, *[x + d[i] for i, x in enumerate(v)]); n += 1
            if n:
                _st.pack_into('<I', z, 4 + W, _zl.adler32(bytes(z[4 + W + 8:])) & 0xffffffff); zones.append((st, ln, bytes(z)))
    if not any(r for _, r in plan): raise EditError('stair %d: no placement fields found; refused, nothing changed' % eid)
    for e, r in plan:
        if r: ed._rec_edit(e, r)
    for e, h in hdrs: g.replace_existing(e, hdr=h)
    pt = g.pt
    MOVE_EXTRA.extend(sorted(S - {eid}))
    for st, ln, z in zones: g.edits = getattr(g, 'edits', []) + [(st + ln + 0.25, lambda st=st, ln=ln, z=z: pt.replace(st, ln, z))]


FLOOR_4B_YEARS = (2021, 2022, 2023)      # c2x-opusmoves 2026-11-27: 4-byte floor move VM PASS on 3 files per year (Arch_Link j33/j36, Technical school j40/j44, Revit-made API floor j52/j55)


def _floor_4b_ok(ed, eid):
    """4-byte floor move allowed without RVTBALLET_SKETCHMOVE_4B: a Floor, in a 2021-2023 file, under the 2020-2023 opt-in RVTBALLET_PRE2024_OPS=1"""
    if os.environ.get('RVTBALLET_PRE2024_OPS') != '1': return False
    try:
        if ed.g.e.trace(eid)[2].get('class') != 'Floor': return False
        fy = _src_year(ed.src)
    except Exception: return False
    return fy in FLOOR_4B_YEARS


def _src_year(path):
    """Revit year of a file from BasicFileInfo, anchored on 'Autodesk Revit NNNN' / 'Format: NNNN' (as segedit.file_version): a bare first
    20xx can come from a central-file path or a build string. None when not found."""
    import re as _r, cfb as _c
    d = bytes(_c.CFB(open(path, 'rb').read()).streams()['BasicFileInfo'].data)
    for off in (0, 1):
        m = _r.search(r'(?:Autodesk Revit|Format:)\s*(20[12]\d)', d[off:].decode('utf-16le', 'ignore'))
        if m: return int(m.group(1))
    return None


def _move_roof(ed, o):
    """Footprint roof move by rule (opt-in RVTBALLET_ENABLE_ROOFMOVE=1), learnt from Revit twin opm_romv1248098 (Facades 2024, MoveElement +1 ft x):
    exactly 6 elements change, numerically: the roof (footprint GLine.m_origin +d), its VarSketch (every Plane.m_origin and GLine.m_origin +d, its one
    Envelope reset to [[1,1],[0,0]]), each boundary CurveElem (GLine.m_origin +d), and the header Outline.m_minmax of all of them (+d).
    Refused when a boundary line references an element outside the sketch (lines picked from / locked to walls: Revit ignores the move, twin
    opm_romv1247352 changed nothing), when the roof hosts anything, for dz, or for any other layout."""
    import re as _re, struct as _st
    eid = o['eid']; g = ed.g
    if o['dz']: raise EditError('roof/floor %d: only a plan move (dz 0) is witnessed; refused, nothing changed' % eid)
    if g.W != 8 and os.environ.get('RVTBALLET_SKETCHMOVE_4B') != '1' and not _floor_4b_ok(ed, eid):
        raise EditError('roof/floor %d: the move rule is Revit-verified on 2024-2026 files, and for floors on 2021-2023 (with RVTBALLET_PRE2024_OPS=1); refused, nothing changed' % eid)
    _lim = 0xFFFFFF00 if g.W == 4 else 2 ** 40      # 4-byte ids read unsigned: -1..-256 are not element references
    _hos = _hosted_on(ed, eid); _co = []
    _rco = os.environ.get('RVTBALLET_ROOF_COMOVE', '1' if g.W == 8 else '0') == '1'      # c7x-opusmoves q151: default on 2024-2026 (judge1 VM PASS 9 files, 3 per year), opt-in on 4-byte years, '0' disables
    if _hos and _rco and g.e.trace(eid)[2].get('class') == 'ProfileRoof' and len(_hos) == 1 and g.e.trace(_hos[0])[2].get('class') == 'FamilyInstance' and not _hosted_on(ed, _hos[0]) and not o['dz'] \
            and any(str(l[1]).startswith('CurtainCellFamRef.') for l in g.e.trace(_hos[0])[3]):      # c7x-opusmoves q155: every co-move witness (2021-2026) is a sloped-glazing CURTAIN PANEL (category -2000170); a skylight or other insert CUTS the roof (opening geometry) and is not witnessed: refused below
        _co = list(_hos)      # c7x-opusmoves item 45 (opt-in): Revit-made roof twins c7rfmv2021/2022/2023: the one hosted instance moves by its Trf origin only (+d)
    elif _hos: raise EditError('roof/floor %d hosts elements (skylights, openings): their co-move is not witnessed; refused, nothing changed' % eid)
    ids = lambda e: {int(x) for l in g.e.trace(e)[3] if l[1] == 'ElementId.m_id' for x in _re.findall(r'(\d+)', str(l[4]))[-1:] if int(x) < _lim}      # leaf ids one per field: a logged list value is cut at 60 chars (rvt_decode), never parse lists
    cls = lambda e: g.e.trace(e)[2].get('class')
    kind = cls(eid); skf = {'ProfileRoof': 'ProfileRoof.m_sketchId', 'Floor': 'ExtrusionHelper.m_sketchId', 'Ceiling': 'ExtrusionHelper.m_sketchId'}.get(kind)      # Ceiling: twin opm_cemv301782 (synthetic 2024 scene), record GLines only      # Floor: twin opm_flmv935200 (Structural 2024), same rule family
    sk = [l for l in g.e.trace(eid)[3] if l[1] == skf] if skf else []
    if len(sk) != 1: raise EditError('roof/floor %d: no single footprint sketch; refused, nothing changed' % eid)
    s = _field64(ed, eid, skf)
    if s is None or cls(s) != 'VarSketch': raise EditError('roof/floor %d: sketch %s is not a VarSketch; refused, nothing changed' % (eid, s))
    _cm = [l for l in g.e.trace(s)[3] if l[1] == 'VarSketch.m_curveObjIdxMap']
    if len(_cm) != 1: raise EditError('roof/floor %d: sketch %d has no single curve map; refused, nothing changed' % (eid, s))
    lines = sorted({int(_re.findall(r'(\d+)', str(l[4]))[-1]) for l in g.e.trace(s)[3] if l[1] == 'std::pair< ElementId, int >.first' and _cm[0][2] <= l[2] < _cm[0][3]})
    if not lines or any(cls(l) != 'CurveElem' for l in lines): raise EditError('roof/floor %d: sketch %d boundary is not plain model lines; refused, nothing changed' % (eid, s))
    sp = _field64(ed, s, 'Sketch.m_sketchPlaneId'); inside = set(lines) | {s, sp}
    for l in lines:
        ext = ids(l) - inside - {l}
        if ext: raise EditError('roof/floor %d: boundary line %d references %s outside the sketch (picked from / locked to other elements): Revit ignores a move of such a roof (twin opm_romv1247352); refused, nothing changed' % (eid, l, sorted(ext)[:3]))
    for e in [eid, s] + lines:
        if g.e.trace(e)[0] != g.pn: raise EditError('roof/floor %d: element %d lives in another partition; refused, nothing changed' % (eid, e))
        if e in getattr(ed, 'ex_hdr', {}): raise EditError('roof/floor %d: element %d header already rewritten in this save; refused, nothing changed' % (eid, e))
    d = (o['dx'], o['dy'], 0.0)
    def shift(e, names, want=None):
        B = _body(ed, e); f = [l for l in g.e.trace(e)[3] if l[1] in names and l[3] - l[2] == 24]
        if want is not None and len(f) != want: raise EditError('roof/floor %d: element %d has %d %s fields (expected %d); refused, nothing changed' % (eid, e, len(f), '/'.join(names), want))
        return [(l[2], 24, _st.pack('<3d', *[a + b for a, b in zip(_st.unpack_from('<3d', B, l[2]), d)])) for l in f]
    # c7x-opusmoves 2026-11-24 (twins opm_romv1248098 / opm_flmv935200, compared field by field): Revit also translates the sketch's own
    # dimensions (Sketch.m_dimIds: refPnts, seg origins, Trf/lastTrf translation, old origins/ref ends, witness lines) and adds d to the
    # sketch plane's OneElementMovablePlaneRef.m_vecInPlane (datum-hosted sketch plane offset)
    _dm = [l for l in g.e.trace(s)[3] if l[1] == 'Sketch.m_dimIds']
    dims = sorted({int(_re.findall(r'(\d+)', str(l[4]))[-1]) for l in g.e.trace(s)[3] if _dm and l[1] == 'ElementId.m_id' and _dm[0][2] <= l[2] < _dm[0][3]}) if _dm else []
    if any(cls(x) != 'LinearDimString' for x in dims): raise EditError('roof/floor %d: sketch %d holds dimensions of an unwitnessed class; refused, nothing changed' % (eid, s))
    for e in dims + [sp]:
        if g.e.trace(e)[0] != g.pn: raise EditError('roof/floor %d: element %d lives in another partition; refused, nothing changed' % (eid, e))
    deps = set(ed.dependents(eid)) - {s, sp} - set(lines) - set(dims) - set(_co)
    if deps: raise EditError('roof/floor %d: other elements depend on it (%s: joins, openings, tags, ...); their update is not witnessed; refused, nothing changed' % (eid, sorted(deps)[:4]))
    plan = [(eid, shift(eid, ('GLine.m_origin',), len(lines)) + (shift(eid, ('Plane.m_origin',)) if kind == 'ProfileRoof' else []) if kind in ('ProfileRoof', 'Ceiling') else shift(eid, ('GLine.m_origin', 'Plane.m_origin')))]      # floor record: every GLine and Plane origin (4 + 2 in the twin); c2x-opusmoves 2026-11-26: a sloped footprint roof record also holds 2 slope Plane.m_origin per sloped edge, Revit moves them +d (twin opm_romv20_155712, Commercial 2020)
    if not plan[0][1]: raise EditError('roof/floor %d: no footprint geometry in the record; refused, nothing changed' % eid)
    se = shift(s, ('GLine.m_origin',), len(lines)) + shift(s, ('Plane.m_origin',))
    env = [l for l in g.e.trace(s)[3] if l[1] == 'Envelope.m_corners' and l[3] - l[2] == 32]
    if not env or len(se) < len(lines) + 1: raise EditError('roof/floor %d: sketch %d layout (%d envelopes) is not the witnessed one; refused, nothing changed' % (eid, s, len(env)))
    se += [(l[2], 32, _st.pack('<4d', 1.0, 1.0, 0.0, 0.0)) for l in env]      # every sketch surface envelope ends in Revit's reset form [[1,1],[0,0]] (twin: 1 of 3 changed, the other 2 already reset)
    plan.append((s, se))
    for l in lines: plan.append((l, shift(l, ('GLine.m_origin',), 1)))
    def dimshift(e):
        B = _body(ed, e); out = []
        for l in g.e.trace(e)[3]:
            n, a, b = l[1], l[2], l[3]
            if n in ('DimSegInfo.m_origin', 'Trf.m_or', 'Dimension.m_oldOrigin', 'GLine.m_origin') and b - a == 24: pts = [a]
            elif n == 'WitnessRefInfo.m_oldRefSegEnds' and b - a == 48: pts = [a, a + 24]
            elif n == 'Dimension.m_lastTrf' and b - a == 96: pts = [a + 72]
            elif n == 'Dimension.m_refPnts' and b - a >= 4 and (b - a - 4) % 24 == 0 and _st.unpack_from('<I', B, a)[0] == (b - a - 4) // 24: pts = [a + 4 + 24 * k for k in range((b - a - 4) // 24)]
            else: continue
            out += [(q, 24, _st.pack('<3d', *[x + y for x, y in zip(_st.unpack_from('<3d', B, q), d)])) for q in pts]
        if not out: raise EditError('roof/floor %d: sketch dimension %d layout not witnessed; refused, nothing changed' % (eid, e))
        return out
    for x in dims: plan.append((x, dimshift(x)))
    _vp = [l for l in g.e.trace(sp)[3] if l[1] == 'OneElementMovablePlaneRef.m_vecInPlane' and l[3] - l[2] == 24]
    if not _vp and kind == 'Floor':      # c2x-opusmoves 2026-11-27 (floors only: no roof/ceiling twin with a free plane yet): API-made floor (Revit 2021 NewFloor, twin opm_flmv21b_297064): free DummyPlaneRef with its own Plane, no datum; Revit moves Plane.m_origin and Trf.m_or by d
        _tsp = g.e.trace(sp)[3]
        _dp = [l for l in _tsp if l[1] == 'DummyPlaneRef.m_pPlane']; _po = [l for l in _tsp if l[1] == 'Plane.m_origin' and l[3] - l[2] == 24]
        _ge = [l for l in _tsp if l[1] == 'GeomRef.m_elemId']
        if len(_dp) == 1 and len(_po) == 1 and len(_ge) == 1 and _body(ed, sp)[_ge[0][2]:_ge[0][3]] == b'\xff' * (_ge[0][3] - _ge[0][2]): _vp = _po
    if len(_vp) != 1: raise EditError('roof/floor %d: sketch plane %d is not a datum-hosted movable plane; refused, nothing changed' % (eid, sp))
    _tr = [l for l in g.e.trace(sp)[3] if l[1] == 'Trf.m_or' and l[3] - l[2] == 24]      # the sketch plane's own transform origin moves too (twin: Trf.m_or (0,0,z) -> (dx,dy,z))
    if len(_tr) != 1: raise EditError('roof/floor %d: sketch plane %d transform layout not witnessed; refused, nothing changed' % (eid, sp))
    _B = _body(ed, sp); plan.append((sp, [(q[2], 24, _st.pack('<3d', *[x + y for x, y in zip(_st.unpack_from('<3d', _B, q[2]), d)])) for q in (_vp[0], _tr[0])]))
    hdrs = []
    def _stub_only(e):      # 2021/2022: sketch line zone records are 18-byte field-less stubs; Revit's twin opm_flmv21_255165 then leaves the line's header outline stale too
        zs = g.locate(e)['zone']
        if not zs or e == eid: return False
        dec = g.e.m.dec
        for st, ln in zs:
            dec.log = []; dec.trace = True
            try: dec.record(g.bj, st, False)
            except Exception: return False
            if dec.log: return False
        return True
    stubs = {e for e in lines if _stub_only(e)}
    for e in [eid, s] + lines:
        if e in stubs: continue
        T = g.template(e); h = bytearray(T['hdr']); f = [(a, b) for n, a, b, v in T['hlog'] if n == 'Outline.m_minmax' and b - a == 48]
        if len(f) != 1: raise EditError('roof/floor %d: element %d header outline not found; refused, nothing changed' % (eid, e))
        v = _st.unpack_from('<6d', h, f[0][0]); _st.pack_into('<6d', h, f[0][0], *[x + d[i % 3] for i, x in enumerate(v)]); hdrs.append((e, bytes(h)))
    zones = []      # geometry caches (zone records): Revit's twin shifts GRep bBox/tightbBox, Plane and GLine origins there too; without them Revit 2024 reads the OLD bbox (VM j23 FAIL)
    import zlib as _zl
    W = g.W; hs = 12 + W
    for e in [eid, s] + lines:
        for st, ln in g.locate(e)['zone']:
            z = bytearray(g.bj[st:st + ln])
            if _st.unpack_from('<I', z, 4 + W + 4)[0] != ln - hs or _st.unpack_from('<I', z, 4 + W)[0] != _zl.adler32(bytes(z[4 + W + 8:])) & 0xffffffff: raise EditError('roof/floor %d: zone record of %d is not the witnessed layout (length/stamp); refused, nothing changed' % (eid, e))
            dec = g.e.m.dec; dec.log = []; dec.trace = True
            try: dec.record(g.bj, st, False)
            except Exception as x: raise EditError('roof/floor %d: zone record of %d does not decode (%s); refused, nothing changed' % (eid, e, str(x)[:80]))
            if not dec.log: continue      # field-less stub zone record (2021/2022 sketch lines, 18 bytes): Revit's twin opm_flmv21_255165 leaves it byte-equal
            n = 0
            for l in dec.log:
                o = l[2] - st
                if l[1] in ('GRep.m_bBox', 'GRep.m_tightbBox') and l[3] - l[2] == 48:
                    v = _st.unpack_from('<6d', z, o); _st.pack_into('<6d', z, o, *[x + d[i % 3] for i, x in enumerate(v)]); n += 1
                elif l[1] in ('Plane.m_origin', 'GLine.m_origin') and l[3] - l[2] == 24:
                    v = _st.unpack_from('<3d', z, o); _st.pack_into('<3d', z, o, *[x + d[i] for i, x in enumerate(v)]); n += 1
            if not n: raise EditError('roof/floor %d: zone record of %d has no bbox/origin fields; refused, nothing changed' % (eid, e))
            _st.pack_into('<I', z, 4 + W, _zl.adler32(bytes(z[4 + W + 8:])) & 0xffffffff); zones.append((st, ln, bytes(z)))
    for e, ed_ in plan: ed._rec_edit(e, ed_)
    for e, h in hdrs: g.replace_existing(e, hdr=h)
    pt = g.pt
    for h in _co:
        if h in getattr(ed, 'ex_hdr', {}): raise EditError('roof %d: hosted element %d already edited in this save; refused, nothing changed' % (eid, h))
        _comove_guard(ed, eid, h)
        ed.move(h, d[0], d[1], 0.0)      # d, not o: o is reused as an offset in the zone loop above
    MOVE_EXTRA.extend([s, sp] + lines + dims + _co)
    for st, ln, z in zones: g.edits = getattr(g, 'edits', []) + [(st + ln + 0.25, lambda st=st, ln=ln, z=z: pt.replace(st, ln, z))]      # same length: the next record's A link is unchanged


def _comove_guard(ed, host, h):
    """c7x-opusmoves: the roof co-move twins (c7rfmv2021/2022/2023) witness only a FREE hosted instance: not pinned, not a group/array member,
    same partition as the roof, and referenced by nothing but its host. Anything else (a tag or dimension on the skylight, a pinned or grouped
    instance) would be moved without its dependents or against Revit's own rules: refused, nothing changed."""
    if _is_pinned(ed, h): raise EditError('roof %d: hosted instance %d is pinned (Element.m_locked); its co-move is not witnessed; refused, nothing changed' % (host, h))
    try: gm = _field64(ed, h, 'GroupMembership.m_groupId')
    except (IndexError, KeyError, StopIteration): gm = None
    if gm is not None and not _noid(gm): raise EditError('roof %d: hosted instance %d is a member of group/array %d; refused, nothing changed' % (host, h, gm))
    if ed.g.e.trace(h)[0] != ed.g.pn: raise EditError('roof %d: hosted instance %d lives in another partition; refused, nothing changed' % (host, h))
    _room_member_refuse(ed, {'eid': h}, 'move')      # q98b: co-moved skylight storing its room
    dep = set(ed.dependents(h)) - {host}
    if dep: raise EditError('roof %d: hosted instance %d is referenced by %s (tags, dimensions, ...): their co-move is not witnessed; refused, nothing changed' % (host, h, sorted(dep)[:3]))


def _move_group(ed, o):
    """Model group move by rule (opt-in RVTBALLET_ENABLE_GROUPMOVE=1, 8-byte files, plan moves), learnt from Revit 2024 twin c7grpmv24c
    (2024 writer_example scene: NewGroup of unhosted FamilyInstances 301563+301564 -> group 301789, then MoveElement +1 ft x): exactly the group
    and its members change, every changed value +d: each member's placement (as our FamilyInstance move), the group record's 2 Trf.m_or
    (previous/current group transform) and 3 Plane.m_origin (reference faces), and the group header Outline.m_minmax. Refused for any member
    that is not a free point-placed FamilyInstance (hosted, hosting, attached, curve-driven, curtain part, pinned, in another group/partition),
    for any other dependent of the group, a pinned group, dz, 4-byte ids, or any other record layout. Groups of joined walls are refused: Revit
    rolls their move back ('Can't keep elements joined', twin j91)."""
    import struct as _st
    eid = o['eid']; g = ed.g
    if g.W != 8: raise EditError('group %d: group move is only witnessed on 2024+ (8-byte id) files; refused, nothing changed' % eid)
    if o['dz']: raise EditError('group %d: only a plan move (dz 0) is witnessed; refused, nothing changed' % eid)
    if _is_pinned(ed, eid): raise EditError('group %d is pinned (Element.m_locked): moving a pinned element is refused, as Revit does; unpin it first' % eid)
    tr = g.e.trace(eid)
    if tr[0] != g.pn: raise EditError('group %d lives in another partition; refused, nothing changed' % eid)
    if eid in getattr(ed, 'ex_hdr', {}): raise EditError('group %d: header already rewritten in this save; refused, nothing changed' % eid)
    gt = _field64(ed, eid, 'GroupMembership.m_groupId')
    try: _gtc = None if gt is None or _noid(gt) else g.e.trace(gt)[2].get('class')
    except Exception: _gtc = None
    if _gtc == 'Pattern': raise EditError('group %d is a member of array %d (Pattern): Revit re-spaces every array member when one moves (twin opm_grpmv840774), not reproduced; refused, nothing changed' % (eid, gt))      # j98: Snowdon Structural 2024 906358
    if _gtc != 'ElementGroupType': raise EditError('group %d: its group type is not readable; refused, nothing changed' % eid)
    mem = [_eid_val(l[4]) for l in tr[3] if l[1] == 'ElementIdPlusIndex.m_elementId']
    for _m in mem: _room_member_refuse(ed, {'eid': _m}, 'move')      # q98b: group member storing its room
    if not mem or len(set(mem)) != len(mem) or any(m is None for m in mem): raise EditError('group %d: member list is not the witnessed layout; refused, nothing changed' % eid)
    for m in mem:
        mt = g.e.trace(m)
        if mt[2].get('class') != 'FamilyInstance': raise EditError('group %d: member %d is a %s; only groups of free family instances are witnessed; refused, nothing changed' % (eid, m, mt[2].get('class')))
        if mt[0] != g.pn: raise EditError('group %d: member %d lives in another partition; refused, nothing changed' % (eid, m))
        if _field64(ed, m, 'GroupMembership.m_groupId') != eid: raise EditError('group %d: member %d does not name the group back; refused, nothing changed' % (eid, m))
        if _is_pinned(ed, m): raise EditError('group %d: member %d is pinned; refused, nothing changed' % (eid, m))
        h = [l for l in mt[3] if l[1] == 'InsertableInst.m_hostId']
        hv = _eid_val(h[0][4]) if h and len(h[0]) > 4 else None
        if hv is not None and not _noid(hv) and hv > 0: raise EditError('group %d: member %d is hosted by %d; refused, nothing changed' % (eid, m, hv))
        if _hosted_on(ed, m): raise EditError('group %d: member %d hosts elements; refused, nothing changed' % (eid, m))
        if _struct_attached(ed, m): raise EditError('group %d: elements are attached to member %d; refused, nothing changed' % (eid, m))
        if any(str(x[1]).startswith(('FamInstCurveDriver.', 'StructFootingUserData.')) for x in mt[3]): raise EditError('group %d: member %d is curve-driven or a footing; refused, nothing changed' % (eid, m))
        if _fi_category(ed, m) in CURTAIN_PART_CATS: raise EditError('group %d: member %d is a curtain/railing part; refused, nothing changed' % (eid, m))
        if m in getattr(ed, 'ex_hdr', {}): raise EditError('group %d: member %d already edited in this save; refused, nothing changed' % (eid, m))
    deps = set(ed.dependents(eid)) - set(mem) - {gt}
    if deps: raise EditError('group %d: other elements depend on it (%s); their update is not witnessed; refused, nothing changed' % (eid, sorted(deps)[:4]))
    d = (o['dx'], o['dy'], 0.0); B = _body(ed, eid)
    tf = [l for l in tr[3] if l[1] == 'Trf.m_or' and l[3] - l[2] == 24]; pf = [l for l in tr[3] if l[1] == 'Plane.m_origin' and l[3] - l[2] == 24]
    if len(tf) != 2 or not pf: raise EditError('group %d: record has %d transforms / %d reference planes (witnessed: 2 / 3); refused, nothing changed' % (eid, len(tf), len(pf)))
    o0 = _st.unpack_from('<3d', B, tf[0][2])
    if any(max(abs(a - b) for a, b in zip(_st.unpack_from('<3d', B, l[2]), o0)) > 1e-9 for l in tf + pf): raise EditError('group %d: transforms and reference planes do not share the group origin (rotated/edited group layout not witnessed); refused, nothing changed' % eid)
    T = g.template(eid); hh = bytearray(T['hdr']); hf = [(a, b) for n, a, b, v in T['hlog'] if n == 'Outline.m_minmax' and b - a == 48]
    if len(hf) != 1: raise EditError('group %d: header outline not found; refused, nothing changed' % eid)
    v = _st.unpack_from('<6d', hh, hf[0][0]); _st.pack_into('<6d', hh, hf[0][0], *[x + d[i % 3] for i, x in enumerate(v)])
    import zlib as _zl
    W = g.W; hs = 12 + W; zones = []      # group geometry cache: Revit's twin shifts its GRep.m_bBox by +d (first compare without it: zone bbox stale)
    for st, ln in g.locate(eid)['zone']:
        z = bytearray(g.bj[st:st + ln])
        if _st.unpack_from('<I', z, 4 + W + 4)[0] != ln - hs or _st.unpack_from('<I', z, 4 + W)[0] != _zl.adler32(bytes(z[4 + W + 8:])) & 0xffffffff: raise EditError('group %d: zone record is not the witnessed layout (length/stamp); refused, nothing changed' % eid)
        dec = g.e.m.dec; dec.log = []; dec.trace = True
        try: dec.record(g.bj, st, False)
        except Exception as x: raise EditError('group %d: zone record does not decode (%s); refused, nothing changed' % (eid, str(x)[:80]))
        n = 0
        for l in dec.log:
            q = l[2] - st
            if l[1] in ('GRep.m_bBox', 'GRep.m_tightbBox') and l[3] - l[2] == 48:
                v = _st.unpack_from('<6d', z, q); _st.pack_into('<6d', z, q, *[x + d[i % 3] for i, x in enumerate(v)]); n += 1
            elif l[1] == 'Trf.m_or' and l[3] - l[2] == 24 and _st.unpack_from('<3d', z, q) == (0.0, 0.0, 0.0): continue      # identity cache transforms: Revit's twin leaves them (0,0,0)
            elif l[1] in ('Plane.m_origin', 'GLine.m_origin', 'Trf.m_or') and l[3] - l[2] == 24: raise EditError('group %d: zone record holds placed geometry (%s), not witnessed; refused, nothing changed' % (eid, l[1]))
        if n:
            _st.pack_into('<I', z, 4 + W, _zl.adler32(bytes(z[4 + W + 8:])) & 0xffffffff); zones.append((st, ln, bytes(z)))
    for m in mem: ed.move(m, o['dx'], o['dy'], 0.0)
    ed._rec_edit(eid, [(l[2], 24, _st.pack('<3d', *[a + b for a, b in zip(_st.unpack_from('<3d', B, l[2]), d)])) for l in tf + pf])
    g.replace_existing(eid, hdr=bytes(hh))
    pt = g.pt
    for st, ln, z in zones: g.edits = getattr(g, 'edits', []) + [(st + ln + 0.25, lambda st=st, ln=ln, z=z: pt.replace(st, ln, z))]      # same length (as _move_roof)
    MOVE_EXTRA.extend(mem)


def _rvtedit_pass(a, b, ops):
    import rvtedit
    ed = rvtedit.Edit(a); deleted = []; ed._deleted_ids = deleted; ed._batch_ops = list(ops)
    ed._rewritten = set(); _rx = ed.g.replace_existing      # c2x-opusmoves q115: remember rewritten survivors for the dangling net (_rewritten)
    def _rx_rec(tid, *a_, **k_): ed._rewritten.add(int(tid)); return _rx(tid, *a_, **k_)
    ed.g.replace_existing = _rx_rec      # c4x-opusyears 139: guards that must see the whole batch (type users)
    _check_batch_names(ops)
    _inplace_refuse(ed, ops)
    for o in ops:
        try:
            if o['op'] == 'delete':
                if o['eid'] in deleted: continue      # already removed by an earlier delete's cascade: no second removal
                deleted += [i for i in _delete(ed, o['eid']) if i not in deleted]
                _attach_net(ed, o['eid'], deleted)      # c2x-opusmoves q75b
            elif o['op'] == 'move':
                if os.environ.get('RVTBALLET_ENABLE_GROUPMOVE') == '1' and ed.g.e.trace(o['eid'])[2].get('class') == 'ElementGroup': _move_group(ed, o); continue      # c7x-opusmoves: twin c7grpmv24c, opt-in until VM proof
                _grp_refuse(ed, o)
                if _is_pinned(ed, o['eid']): raise EditError('element %d is pinned (Element.m_locked): moving a pinned element is refused, as Revit does; unpin it first' % o['eid'])
                _o0 = _trf_or(ed, o['eid'])
                try:
                    if os.environ.get('RVTBALLET_ENABLE_RAILMOVE') == '1' and ed.g.e.trace(o['eid'])[2].get('class') == 'BaseRailing': _move_railing(ed, o); continue
                    if any(str(x[1]).startswith('StructFootingUserData.') for x in ed.g.e.trace(o['eid'])[3]): raise EditError('element %d: move refused, it is a structural footing (StructFootingUserData / StructAttachInfo): its bounding box does not follow the placement origin (rst_basic 2023 element 512451: box shift 0 for a requested 1 ft move)' % o['eid'])
                    if _o0 == (0.0, 0.0, 0.0) and ed.g.e.trace(o['eid'])[2].get('class') != 'RvtLinkInstance' and not any(str(x[1]).startswith('GLine') for x in ed.g.e.trace(o['eid'])[3]): raise EditError('element %d: move refused, its placement origin Trf.m_or is exactly (0,0,0) (host-relative or unplaced), so a move would not change the record; nothing was changed' % o['eid'])
                    _move_roombounding_refuse(ed, o, 'move')      # c7x-opusmoves q74
                    _col_attach_refuse(ed, o, 'move')      # c2x-opusmoves q75
                    _refuse_attached(ed, o, 'move')      # c4x-opusyears 74: attached framing / coupled analytical model (Revit twin moves them too)
                    _refuse_hosted_insert(ed, o, 'move')
                    if any(str(x[1]).startswith('FamInstCurveDriver.') for x in ed.g.e.trace(o['eid'])[3]): raise EditError('element %d: move refused, it is a curve-located family instance (beam / brace: FamInstCurveDriver with its own curve, end joins and cached extents); moving only its placement origin makes the box inconsistent (measured on Snowdon Structural 2024 and rst_basic 2023). Columns and point-located instances are supported' % o['eid'])
                    if any(str(x[1]).startswith('LinearDimString') for x in ed.g.e.trace(o['eid'])[3]) or ed.g.e.trace(o['eid'])[2].get('class') == 'LinearDimString': raise EditError('element %d is a dimension: Revit does not honour a moved dimension record, so the move is refused' % o['eid'])
                    _cls = ed.g.e.trace(o['eid'])[2].get('class')
                    if _cls == 'FamilyInstance' and os.environ.get('RVTBALLET_MOVE_CURTAIN') != '1' and _fi_category(ed, o['eid']) in CURTAIN_PART_CATS: raise EditError('element %d is a %s: its position comes from its host system (curtain grid lines or railing path; Revit rebuilds it from the host), so moving the record alone is refused; nothing was changed' % (o['eid'], CURTAIN_PART_CATS[_fi_category(ed, o['eid'])]))      # c5x-opusyears: same class as the refused curtain delete (Arch_Link_Model 2021 mullion 235199)
                    if _cls == 'Viewport' and os.environ.get('RVTBALLET_ENABLE_VIEWPORTMOVE') == '1': _move_viewport(ed, o); continue
                    if _cls == 'StairsElement' and os.environ.get('RVTBALLET_ENABLE_STAIRMOVE') == '1': _move_stair(ed, o); continue      # c6x-rvtwrite item 19: opt-in, 2024 plan moves, VM judge1 PASS with strict twin
                    if _cls == 'ProfileRoof' and os.environ.get('RVTBALLET_ENABLE_ROOFMOVE', '1') == '1': _move_roof(ed, o); continue      # default ON 2024-2026 (c7x-opusmoves 2026-11-24: VM PASS 2024/2025/2026, product SAVE AS byte-identical to the VM-PASS file)
                    if _cls == 'Floor' and os.environ.get('RVTBALLET_ENABLE_FLOORMOVE', '1') == '1': _move_roof(ed, o); continue
                    if _cls == 'Ceiling' and (os.environ.get('RVTBALLET_ENABLE_CEILINGMOVE') == '1' or (os.environ.get('RVTBALLET_ENABLE_CEILINGMOVE') is None and (_src_year(ed.src) or 0) >= 2024)): _move_roof(ed, o); continue      # c7x-opusmoves: same rule; c2x-opusmoves q139: default on 2024-2026 (3 VM judge1 strict PASS files per year: Construction/synthetic + Precast CHS + CSY, Revit-derived dependents == Revit twin); 2020-2023 opt-in; '0' refuses      # c7x-opusmoves: free-sketch floor by the same rule (twin opm_flmv935200), opt-in until VM proof      # c7x-opusmoves: footprint roof by rule (twin opm_romv1248098), opt-in until VM proof
                    if _cls == 'RvtLinkInstance' and os.environ.get('RVTBALLET_MOVE_ANY') != '1':      # Revit VM readback: 2024 HVAC, 2025 Structural and 2026 Structural (origin 1,0,0, other links unchanged); other years not verified
                        import re as _re, cfb as _cfb
                        try: _fy = int(_re.search(r'(20[12]\d)', bytes(_cfb.CFB(open(ed.src, 'rb').read()).streams()['BasicFileInfo'].data).decode('utf-16le', 'ignore')).group(1))
                        except Exception: _fy = 0
                        if _fy not in (2020, 2021, 2022, 2023, 2024, 2025, 2026): raise EditError('element %d: Revit link instance move is only verified on Revit 2020-2026 files (this file is %s): refused' % (o['eid'], _fy or 'unknown'))      # c6x-opusfams 2026-11-22: 2020-2023 Revit VM judge1 PASS (rst_basic link 1250030 +1 ft, readback exact); 2020-2023 still need RVTBALLET_PRE2024_OPS=1
                    elif _cls == 'ImportInstance' and os.environ.get('RVTBALLET_MOVE_ANY') != '1':      # c6x-opusfams 2026-11-25: Revit 2020 VM, rst_basic CAD import 1382841 +1 ft: our output flaps beam 1176633 between opens while Revit's own move (of_cadmv20_revitself) is stable; 2021-2023 judge1 PASS
                        import re as _re, cfb as _cfb
                        try: _fy = int(_re.search(r'(20[12]\d)', bytes(_cfb.CFB(open(ed.src, 'rb').read()).streams()['BasicFileInfo'].data).decode('utf-16le', 'ignore')).group(1))
                        except Exception: _fy = 0
                        if _fy == 2020 or not _fy: raise EditError('element %d: CAD import (ImportInstance) move is refused on Revit %s files: the Revit 2020 VM shows a dependent element changing between opens after our move, so it is not verified; nothing was changed' % (o['eid'], _fy or 'unknown'))
                    elif _cls == 'SWall' and os.environ.get('RVTBALLET_MOVE_ANY') != '1':      # isolated straight walls only; rvtedit.move adds the hosted/cutting-dependents and touching-wall (auto-join) refusals
                        import re as _re, cfb as _cfb
                        try: _fy = int(_re.search(r'(20[12]\d)', bytes(_cfb.CFB(open(ed.src, 'rb').read()).streams()['BasicFileInfo'].data).decode('utf-16le', 'ignore')).group(1))
                        except Exception: _fy = 0
                        if _fy not in WALL_MOVE_YEARS and not (_fy in WALL_COMOVE_YEARS and os.environ.get('RVTBALLET_ENABLE_WALL_COMOVE') == '1' and (_w0 := _wall_not_isolated(ed, o['eid'])) and all(r.startswith('hosts ') for r in _w0)): raise EditError('element %d is a wall: wall move is only Revit-verified on %s files (this file is %s): refused, nothing changed' % (o['eid'], '/'.join(map(str, WALL_MOVE_YEARS)), _fy or 'unknown'))
                        if o['dz'] and os.environ.get('RVTBALLET_WALL_MOVE_DZ') != '1': raise EditError('element %d is a wall: a vertical move is refused (only horizontal wall moves are Revit-verified; a vertical move would shift the location line and faces while the Base Offset parameter keeps its old value); nothing changed' % o['eid'])      # c1x-opusmoves 2026-11-23: dz was accepted with no VM evidence (Facades 2024 802696: GLine/planes z +1, base offset untouched); twin opm_wdz802696 queued
                        _wb = _wall_not_isolated(ed, o['eid'])
                        if _wb and all(r.startswith('hosts ') for r in _wb) and os.environ.get('RVTBALLET_ENABLE_WALL_COMOVE') == '1':
                            _move_wall_with_hosted(ed, o); continue
                        if _wb: raise EditError('element %d is a wall that is not isolated (%s): Revit moves joined walls together with their neighbours (end params, envelopes, edge history), the writer would leave them stale, so the move is refused; nothing changed' % (o['eid'], ', '.join(_wb)))
                    elif _cls == 'RoomElem' and os.environ.get('RVTBALLET_MOVE_ANY') != '1': raise EditError('element %d is a room: room move is refused by design: Revit re-anchors the room reference ids (RoomElem m_ref0/m_ref1) and its tag placements to other elements by a geometric search (Revit-made twin c3xroomy), which the writer cannot reproduce; nothing was changed' % o['eid'])      # c2x-opusmoves item 11
                    elif _cls not in MOVE_VM_VERIFIED and os.environ.get('RVTBALLET_MOVE_ANY') != '1': raise EditError('element %d is a %s: moving this class has no Revit-verified implementation (verified: %s; walls, floors, roofs and ceilings have their own checked paths), so the move is refused' % (o['eid'], _cls, ', '.join(sorted(MOVE_VM_VERIFIED))))
                    ed.move(o['eid'], o['dx'], o['dy'], o['dz'])
                except NotImplementedError as ne:
                    if ('class Level' in str(ne) or 'class Grid' in str(ne)) and os.environ.get('RVTBALLET_ENABLE_LEVELMOVE') == '1': _move_datum(ed, dict(o, cls='Level' if 'class Level' in str(ne) else 'Grid')); continue      # view annotations (TextNote): origin in TextElement.m_orig, 2D in the view plane
                    if 'class TextNote' not in str(ne): raise
                    if o['dz']: raise NotImplementedError('annotation move needs dz = 0')
                    if os.environ.get('RVTBALLET_ENABLE_LEADERNOTEMOVE') == '0':      # active leader (Leader.m_type != 0): Revit moves the leader end and elbow with the note (VM readback, 3 notes in 2024 and 2026: all +dx); on by default, opt-out =0
                        import struct
                        ld = {l[1]: l for l in ed.g.e.trace(o['eid'])[3]}
                        if 'Leader.m_type' in ld and struct.unpack_from('<i', _body(ed, o['eid']), ld['Leader.m_type'][2])[0] != 0: raise NotImplementedError('text note with an active leader: moving it is switched off (RVTBALLET_ENABLE_LEADERNOTEMOVE=0)')
                    ed.move_annotation(o['eid'], o['dx'], o['dy'])
            elif o['op'] == 'rotate':
                _grp_refuse(ed, o)
                if _is_pinned(ed, o['eid']): raise EditError('element %d is pinned (Element.m_locked): rotating a pinned element is refused, as Revit does; unpin it first' % o['eid'])
                if any(str(x[1]).startswith('StructFootingUserData.') for x in ed.g.e.trace(o['eid'])[3]): raise EditError('element %d: rotate refused, it is a structural footing (StructFootingUserData / StructAttachInfo): its box does not follow the placement frame (a 1 ft move measured box shift 0 on rst_basic 2023 512451)' % o['eid'])
                _move_roombounding_refuse(ed, o, 'rotate')      # c7x-opusmoves q74
                _col_attach_refuse(ed, o, 'rotate')      # c2x-opusmoves q75
                _refuse_attached(ed, o, 'rotate')
                _refuse_hosted_insert(ed, o, 'rotate')
                _refuse_inexact_bbox_rotate(ed, o)
                _refuse_vertical_workplane(ed, o)      # c2x-rvtdiff 2026-11-26: Revit 2022 twin opm_rot22_254131 rolled back the Z rotate of a work-plane-based generic model on a vertical plane ('Can't rotate element into this position'); the writer used to accept it
                if any(str(x[1]).startswith('FamInstCurveDriver.') for x in ed.g.e.trace(o['eid'])[3]): raise EditError('element %d: rotate refused, it is a curve-located family instance (beam / brace: FamInstCurveDriver with its own curve, end joins and cached extents); rotating only its placement frame makes the record inconsistent. Columns and point-located instances are supported' % o['eid'])
                if ed.g.e.trace(o['eid'])[2].get('class') == 'SWall' and _hosted_on(ed, o['eid']) and os.environ.get('RVTBALLET_MOVE_ANY') != '1':      # c1x-opusmoves 2026-11-23: the opt-in isolated-wall rotate accepted Facades 2024 wall 802674, which hosts window 802675 + 4 nested GMs (m_hostId only): they would stay at their old position
                    _h = _hosted_on(ed, o['eid']); raise EditError('element %d is a wall that hosts %d element(s) %s: rotating it would leave them at their old position (Revit rotates hosted doors/windows with their wall; not reproduced); nothing changed' % (o['eid'], len(_h), _h[:4]))
                ed.rotate(o['eid'], o['deg'])
                if ed.g.e.trace(o['eid'])[2].get('class') == 'SWall': WALLROT[0] = True      # isolated-wall rotate (opt-in): its record + item rewrite spans the whole element, the gate's span/budget rules for a single placement edit are widened for it only
            elif o['op'] == 'change_type': _change_type(ed, o)
            elif o['op'] == 'set_link_path': _set_link_path(ed, o)
            elif o['op'] == 'set_link_load': _set_link_load(ed, o)
            elif o['op'] == 'set_link_override': _set_link_override(ed, o)
            elif o['op'] == 'set_num': _set_num_by_pid(ed, o)
            elif o['op'] == 'set_type_num': _set_type_num(ed, a, o)
            elif o['op'] == 'set_type_eid': _set_type_eid(ed, a, o)
            elif o['op'] == 'set_type_yesno': _set_type_yesno(ed, a, o)
            elif o['op'] == 'set_type_material': _set_type_material(ed, a, o)
            elif o['op'] == 'set_text': _set_text(ed, o)
            elif o['op'] == 'set_room_bounding': _set_room_bounding(ed, o)
            elif o['op'] == 'set_string' and o.get('_surrogate_of'):      # c4x-opusyears 213: surrogate half of a cross-partition co-rename
                old_n = [l[4] for l in ed.g.e.trace(o['eid'])[3] if l[1] == 'FamilySurrogateBase.m_name']
                if len(old_n) != 1: raise EditError('surrogate %d of type %d has no single name field: rename refused, nothing was changed' % (o['eid'], o['_surrogate_of']))
                if old_n[0] != o['value']: ed._str_edit(o['eid'], 'FamilySurrogateBase.m_name', o['value'], old_n[0])
                COPAIR_DONE.append((o['eid'], o['_surrogate_of'], o['value']))      # c4x-opusyears 227: declared by the save path after a strict readback
            elif o['op'] == 'set_string' and o.get('field') == FAMNAME_FIELD:      # c4x-opusyears 237: family + FamilySurrogate co-rename (same partition), declared by the save path after a strict read-back
                _check_element_name(o['value'])
                sid, old_n = _check_family_rename(ed, a, o)
                ed._str_edit(o['eid'], FAMNAME_FIELD, o['value'], old_n)
                ed._str_edit(sid, 'FamilySurrogateBase.m_name', o['value'], old_n)
                COPAIR_DONE.append((sid, o['eid'], o['value'])); FAMRENAME_DONE.append((o['eid'], old_n, o['value']))
            elif o['op'] == 'set_string' and o.get('kind') == 'AString': _set_string_by_pid(ed, o)
            elif o['field'] == 'ParamValueAString.m_value' and _text_match_route(ed, o): pass
            elif o['field'] == 'ParamValueAString.m_value': ed.set_string(o['eid'], o['match'], o['value'])
            else:
                if o['field'] in ('DatumPlane.m_text', 'DBView.m_viewName', 'SymbolInfo.m_name', LINKNAME_FIELD): _check_element_name(o['value'])
                if o['field'] in ('DatumPlane.m_text', 'DBView.m_viewName'): _check_datum_name_unique(a, o)
                if o['field'] == 'SymbolInfo.m_name': _check_type_rename_class(ed, o); _check_symbol_name_unique(a, o); _check_typeclass_name_unique(ed, a, o); _check_rename_surrogate_pair(ed, a, o)
                ed._str_edit(o['eid'], o['field'], o['value'], o['match'])
                for sid in o.pop('_copair', []):      # c4x-opusyears 202 opt-in: same partition required (the backend refuses a cross-partition save)
                    if sid in o.get('_copair_split', ()): continue      # 213: rewritten by its own pass in the surrogate's partition
                    if ed.g.e.trace(sid)[0] != ed.g.e.trace(o['eid'])[0]: raise EditError('type %d and its surrogate %d live in different partitions: co-rename not supported, nothing was changed' % (o['eid'], sid))
                    old_n = [l[4] for l in ed.g.e.trace(sid)[3] if l[1] == 'FamilySurrogateBase.m_name']
                    if len(old_n) != 1: raise EditError('surrogate %d of type %d has no single name field: rename refused, nothing was changed' % (sid, o['eid']))
                    ed._str_edit(sid, 'FamilySurrogateBase.m_name', o['value'], old_n[0])
                    COPAIR_DONE.append((sid, o['eid'], o['value']))      # c4x-opusyears 227
        except (IndexError, KeyError, StopIteration, AssertionError, struct_error()) as e:
            try: _gone = o['eid'] not in ed.g.e.m.ids
            except Exception: _gone = False
            if _gone: raise EditError('element %d does not exist in this file (deleted or never present): %s refused; nothing was changed' % (o['eid'], o['op']))
            hint = ' (the record layout of this kind of element, e.g. a group member, is not handled by the edit backend)' if o['op'] in ('move', 'rotate') else ''
            if o['op'] == 'set_string' and o.get('field') in ('DatumPlane.m_text', 'DBView.m_viewName', 'SymbolInfo.m_name', LINKNAME_FIELD): hint = ' (this element does not have that name field: %s is only for %s, or the match text is not its current name)' % (o['field'], {'DatumPlane.m_text': 'Levels and Grids', 'DBView.m_viewName': 'views', 'SymbolInfo.m_name': 'family types', LINKNAME_FIELD: 'placed Revit link instances (not the link type)'}[o['field']])
            if o['op'] == 'set_string' and o.get('field') == 'ParamValueAString.m_value': hint = ' (this element has no stored string parameter value matching that name/match text: CAD links, imports and similar elements keep none, so nothing can be set)'
            if o['op'] == 'rotate' and isinstance(e, KeyError): hint = ' (rotate is only supported for placed family instances such as columns, doors and furniture; walls, floors and annotations cannot be rotated here)'
            raise EditError('element %d: %s could not be applied (%s)%s; nothing was changed' % (o['eid'], o.get('field') or o['op'] + (' parameter %s' % o['pid'] if o.get('pid') is not None else ''), type(e).__name__, hint))
        except RuntimeError as e:        # e.g. rvtedit: 'element N lives in Partitions/X but this save edits Partitions/Y' (one partition per save)
            hint = ' (rotate is only supported for placed family instances such as columns, doors and furniture; walls, floors and annotations cannot be rotated here)' if o['op'] == 'rotate' and isinstance(e, NotImplementedError) else ''
            raise EditError('edit refused by the edit backend: %s%s' % (e, hint))
    try: ed.save(b)
    except RuntimeError as e: raise EditError('save refused by the edit backend: %s' % e)
    _ids = sorted({o['eid'] for o in ops if o['op'] in ('set_type_yesno', 'set_type_eid', 'set_type_material', 'set_type_num')})
    if _ids and os.path.getsize(b) < 400 * 1024 * 1024:      # (a second Gen of a huge file would double the memory: the gate still checks those)      # c1x-rvttype 2026-11-22: a type edit whose output no longer lets the reader find the edited element (seen: yes/no create bypassed onto a 2025 file) must fail here, not reach the gate or the user
        import rvtgen as _rg
        _i = None; _g2 = None
        try:
            _g2 = _rg.Gen(b)
            for _i in _ids: _g2.e.trace(_i)
        except Exception as _e: raise EditError('type edit refused: the output no longer reads back element %s (%s); nothing was changed' % (_i, type(_e).__name__))
        finally: _g2 = None
    try:      # the members this writer actually rewrote, declared to the gate (savegate dirty_members rule): a flip in any OTHER member of the partition is then refused
        for pn, pt in ed.g.e.parts.items(): _DIRTY.d.setdefault(pn, set()).update(k for k, m in enumerate(pt.mem) if m.get('dirty'))
    except Exception: _DIRTY.d = None      # unknown: declare nothing (the gate's other checks still apply)
    for _e, _par, _kids, _dx, _dy, _dz in ed.__dict__.get('_asm_moved', []):
        for _m in [_par] + list(_kids):
            if _m != _e: ASM_MOVED.append((_m, _dx, _dy, _dz))
    return deleted


def _value_entry(log, kind, id_entry):
    """the value entry that belongs to a parameter-id entry, by exact byte contiguity. Layout (measured on 2024 records): String and Int values come directly AFTER their id, Double values directly BEFORE it
    (a value can also be contiguous with the NEXT parameter's id, so the order of the two checks matters per kind)"""
    vname = 'ParamValue%s.m_value' % kind
    after = next((x for x in log if x[1] == vname and x[2] == id_entry[3]), None); before = next((x for x in log if x[1] == vname and x[3] == id_entry[2]), None)
    return (before or after) if kind == 'Double' else (after or before)


def _refuse_nested_family_param(recs, eid, pid):
    """c4x-opusyears 179: family parameters of a shared nested assembly are associated between parent and sub-instances
    (FamilyInstance.m_superInstanceId): Revit pushes a parent value to the sub-instance and drives the sub-instance from the parent, so a
    bare value write on either leaves the other stale. Refuse family-parameter (positive id) set_num on a nesting parent or a sub-instance."""
    import re as _re
    me = None; kids = []
    for (e, c), r in recs.items():
        if c != 'FamilyInstance': continue
        m = _re.search(r"'m_superInstanceId': EID\((\d+)\)", str(r.get('fields', {})))
        sup = int(m.group(1)) if m else None
        if int(e) == int(eid): me = sup
        elif sup == int(eid): kids.append(int(e))
    if kids: raise EditError('element %d has %d shared nested sub-instance(s) (%s): its family parameter %d may drive them (associated parameters), Revit updates them and this editor does not; refused, nothing was changed' % (eid, len(kids), kids[:5], pid))
    if me is not None and not _noid(me) and me > 0: raise EditError('element %d is a shared nested sub-instance of %d: its family parameter %d may be driven by the parent (associated parameters); refused, nothing was changed' % (eid, me, pid))


def _refuse_formula_param(recs, pid, caption=None):
    """c4x-opusyears 173/175: a family parameter driven by a formula (Family.m_familyParams m_params entry with m_oExpression; 24 of 348
    type params on the Autodesk 2024 Construction template) or a reporting parameter (m_reporting) is computed by Revit: a written value
    would disagree with the formula / measurement. Refused for type (set_type_num/eid) and instance (set_num, positive pid) writes."""
    for (e, c), r in recs.items():
        if str(c) != 'Family': continue
        fp = (r.get('fields') or {}).get('m_familyParams'); fp = fp.get('obj', fp) if isinstance(fp, dict) else {}
        for q in (fp.get('m_params') or []) if isinstance(fp, dict) else []:
            if not isinstance(q, dict) or _eid_val(q.get('m_paramId')) != pid: continue
            if q.get('m_oExpression') not in (None, '', {}): raise EditError('parameter %d (%s) is driven by a formula in family %d: Revit computes its value, a written value would disagree with the formula; refused, nothing was changed' % (pid, caption, int(e)))
            if q.get('m_reporting') not in (None, 0, '0', False): raise EditError('parameter %d (%s) is a REPORTING parameter of family %d (read-only, measured by Revit): refused, nothing was changed' % (pid, caption, int(e)))
        for q in (fp.get('m_params') or []) if isinstance(fp, dict) else []:      # c4x-opusyears 183: another parameter's formula READS pid (Width = 2 * Depth): Revit recomputes it, a bare write of pid leaves it stale
            ex = q.get('m_oExpression') if isinstance(q, dict) else None
            if ex in (None, '', {}) or _eid_val(q.get('m_paramId')) == pid: continue
            if pid in {int(x) for x in __import__('re').findall(r"'m_paramId': EID\((\d+)\)", str(ex))}:
                raise EditError('parameter %d (%s) is read by the formula of parameter %s in family %d: Revit recomputes that value, a bare write leaves it stale; refused, nothing was changed' % (pid, caption, _eid_val(q.get('m_paramId')), int(e)))


def _refuse_non_type_family_param(src, pid, eid):
    """c4x-opusyears 156 (Revit VM j117b, Snowdon HVAC 2024 duct fitting symbol 671119): a FamilySymbol also stores NamedParam values for INSTANCE
    parameters of its family (ParamElemFamily m_pParamDef ... m_instanceParam = 1, e.g. 'Shoulder Length'); a set_type_num on one wrote a value Revit does
    not show on the type ('parameter missing' on readback). Only a user-visible, writable TYPE parameter (m_instanceParam 0, m_readOnly 0, m_userVisible 1)
    may be edited as a type value; built-in (negative) ids keep their own checks. An unreadable definition is refused."""
    if pid is None or pid < 0: return
    rr = os.path.expanduser('~/rvt-research')
    if rr not in sys.path: sys.path.insert(0, rr)
    import rvt_xcache
    try: recs = rvt_xcache.get_x_ro(src)['recs']
    except Exception as x: raise EditError('could not read the definition of parameter %d (%s): refused, nothing was changed' % (pid, type(x).__name__))
    f = None
    for (e, c), r in recs.items():
        if int(e) == pid and str(c).startswith('ParamElem'): f = r.get('fields') or {}; break
    if f is None: raise EditError('parameter %d of type %d has no readable family parameter definition: refused, nothing was changed' % (pid, eid))
    d = f.get('m_pParamDef'); d = d.get('obj', d) if isinstance(d, dict) else {}
    inst, ro, vis = f.get('m_instanceParam', d.get('m_instanceParam')), d.get('m_readOnly'), d.get('m_userVisible')
    if str(inst) != '0': raise EditError('parameter %d (%s) is an INSTANCE parameter of the family (m_instanceParam %r): the value stored on type %d is not a type value Revit shows; refused, nothing was changed' % (pid, d.get('m_caption'), inst, eid))
    if str(ro) != '0' or str(vis) != '1': raise EditError('parameter %d (%s) is read-only or hidden (m_readOnly %r, m_userVisible %r): refused, nothing was changed' % (pid, d.get('m_caption'), ro, vis))
    _refuse_formula_param(recs, pid, d.get('m_caption'))


def _set_type_num(ed, src, o):
    """overwrite the Double of ONE NamedParam (type parameter, keyed by the family parameter element id) of a FamilySymbol. Refused unless the element is a type with exactly one such entry and the parameter has no formula."""
    if os.environ.get('RVTBALLET_TYPENUM_ANY_YEAR') != '1':      # Revit-verified on 2024 only (VM probe 1379030 Slot Width); a 2022 file was accepted unchecked
        import re as _re, cfb as _cfb
        try: fy = int(_re.search(r'(20[12]\d)', bytes(_cfb.CFB(open(src, 'rb').read()).streams()['BasicFileInfo'].data).decode('utf-16le', 'ignore')).group(1))
        except Exception: raise EditError('type parameter edit refused: cannot read the Revit version of the file')
        if fy not in (2024, 2025, 2026): raise EditError('type parameter edit is only verified on Revit 2024/2025/2026 files (this file is %d): refused' % fy)      # 2025: c6x-opusfams VM of_tt25 (HVAC type 1520245 Height, judge1 PASS, 1 of 10191 differs)
    try: _mid = _field64(ed, o['eid'], 'FamilySymbol.m_masterId')
    except (IndexError, KeyError): raise EditError('element %d does not exist in this file: set_type_num refused' % o['eid'])
    if _mid is not None and not _noid(_mid): raise EditError('element %d is a derived symbol of type %d (FamilySymbol.m_masterId set): edit the master type instead; nothing was changed' % (o['eid'], _mid))
    if os.environ.get('RVTBALLET_TYPENUM_PLACED') != '1':
        n_used = _type_users(ed, src, o['eid'])
        if n_used: raise EditError('type %d is used by %d placed element(s): Revit regenerates their geometry from a type value, a bare type write leaves them at the old size (Revit VM, Snowdon Structural 2024 column type 605926 h 2 -> 3: instance 606069 volume and element hash unchanged); refused, nothing was changed' % (o['eid'], n_used))
    _refuse_if_derived_copies(ed, src, o['eid'], 'type parameter edit')
    _refuse_if_symbol_referenced(src, o['eid'], 'type parameter edit')
    pid = o.get('pid')
    if pid is None:
        rr = os.path.expanduser('~/rvt-research')
        if rr not in sys.path: sys.path.insert(0, rr)
        import rvt_xcache, rvt_famparams as F
        cap = F.captions(rvt_xcache.get_x_ro(src)['recs']); hit = [i for i, c in cap.items() if c == o['param']]
        stored = {_eid_val(l[4]) for l in ed.g.e.trace(o['eid'])[3] if l[1] == 'NamedParam.m_paramId'}
        hit = [i for i in hit if i in stored]
        if len(hit) != 1: raise EditError('type parameter %r: %d matching entries stored on element %d (need exactly 1; give pid)' % (o['param'], len(hit), o['eid']))
        pid = hit[0]
    _refuse_non_type_family_param(src, pid, o['eid'])
    log = ed.g.e.trace(o['eid'])[3]; n = [k for k, l in enumerate(log) if l[1] == 'NamedParam.m_paramId' and _eid_val(l[4]) == pid]
    if len(n) != 1: raise EditError('element %d has %d NamedParam entries for parameter %d (need exactly 1; is it a type?)' % (o['eid'], len(n), pid))
    k = n[0]
    for j in range(k - 1, max(k - 12, -1), -1):
        if log[j][1] == 'NamedParam.m_value':
            try: same = float(log[j][4]) == float(o['value'])
            except (TypeError, ValueError): same = False
            if same: raise EditError('type parameter %r of element %d already has value %r: nothing to change, refused (no needless rewrite)' % (o['param'], o['eid'], o['value']))
            break
    ed.set_type_param(o['eid'], pid, o['value'])


def _change_type_nested_refuse(ed, eid):
    """c4x-opusyears 135: a type change of an instance with shared nested sub-instances (FamilyInstance.m_superInstanceId = eid) makes Revit delete the
    old sub-instances and create the new type's ones (same reason delete refuses them, c6x-rvtwrite item 160); a sub-instance itself is driven by its
    parent's family. A record-only type swap leaves them stale: refused, nothing changed."""
    import rvt_xcache, re as _re
    needle = "'m_superInstanceId': EID(%d)" % int(eid); mine = None; kids = []
    for k2, r2 in rvt_xcache.get_x_ro(ed.src)['recs'].items():
        if k2[1] != 'FamilyInstance': continue
        f2 = str(r2.get('fields'))
        if int(k2[0]) == int(eid): mine = f2
        elif needle in f2: kids.append(int(k2[0]))
    if kids: raise EditError('element %d has %d nested sub-instance(s) (%s): Revit replaces them when the type changes, this editor does not; change_type refused, nothing was changed' % (eid, len(kids), kids[:5]))
    m = _re.search(r"'m_superInstanceId': EID\((\d+)\)", mine or '')
    if m and not _noid(int(m.group(1))) and int(m.group(1)) > 0: raise EditError('element %d is a nested sub-instance of %s: its type is driven by the parent family; change_type refused, nothing was changed' % (eid, m.group(1)))
    hm = _re.search(r"'m_hostId': EID\((\d+)\)", mine or '')      # c6x-rvtwrite 126: Revit judge1 twin 2026 (window 303696 in wall 303689): the twin re-cuts the host, wall Volume/Area change (445.31 -> 443.77); our record-only swap leaves them stale
    if hm and not _noid(int(hm.group(1))) and int(hm.group(1)) > 0 and os.environ.get('RVTBALLET_CHANGETYPE_HOSTED') != '1': raise EditError('element %d is hosted by element %s: Revit re-cuts the host for the new type and updates its Volume/Area, this editor leaves the host values stale (Revit-twin measured); change_type refused, nothing was changed (RVTBALLET_CHANGETYPE_HOSTED=1 overrides for research)' % (eid, hm.group(1)))


def _inplace_refuse(ed, ops):
    """c4x-opusyears 133: an IN-PLACE family instance (named by FamilySymbol.m_ownerInstanceId) owns its family: Revit deletes the family with the
    instance and keeps the family geometry relative to it, so a record-only delete/move/rotate/change_type leaves an orphan family or a stale
    owner reference. No public 2024-2026 sample has one (2020 Residential: 201267, 205611); refused on every year until a Revit pair says otherwise.
    An unreadable census refuses the op (geometry/structure ops only)."""
    risky = {o['eid'] for o in ops if o.get('op') in ('delete', 'move', 'rotate', 'change_type') and isinstance(o.get('eid'), int)}
    if not risky: return
    from . import fastquery as _fq
    own = {}
    try: rows = _fq.collect(ed.src, cls='FamilySymbol', fields=['m_ownerInstanceId'], names=False)      # 2020 Residential 201267 -> 201265
    except Exception as x: raise EditError('could not check whether the edited elements are in-place family instances (%s): refused, nothing was changed' % type(x).__name__)
    for r in rows:
        v = r.get('m_ownerInstanceId')
        if isinstance(v, int) and v in risky: own.setdefault(v, 'an in-place family instance (it owns family type %d)' % r['id'])
    import re as _re, rvt_xcache      # m_instId is nested (not a light collect field): regex over the cached record fields of the two owner classes
    pat = _re.compile(r"'m_instId': EID\((\d+)\)")
    what = {'BaseRailingSym': 'a baluster/post template instance owned by railing type %d'}      # c4x-opusyears 105: 2020 Residential 163727, Commercial 214880. NOT SWall.m_instId: that lists the wall's hosted inserts (door 147540 in wall 146497), not owned instances
    try:
        for k, r in rvt_xcache.get_x_ro(ed.src)['recs'].items():
            if str(k[1]) in what:
                for x in pat.findall(str(r.get('fields'))):
                    if int(x) in risky: own.setdefault(int(x), what[str(k[1])] % int(k[0]))
    except Exception as x: raise EditError('could not check whether the edited elements are owned instances (%s): refused, nothing was changed' % type(x).__name__)
    for e in sorted(risky):
        if e in own: raise EditError('element %d is %s: Revit edits or deletes it together with its owner, a record-only edit would leave the owner orphaned or stale; refused, nothing was changed. Edit it in Revit.' % (e, own[e]))


def _derived_of(ed, src, eid):
    """ids of FamilySymbols derived from `eid` (FamilySymbol.m_masterId == eid). c4x-opusyears 147: a derived symbol stores a full COPY of the master's
    NamedParam values (2020 Residential, 4/4 master/derived pairs: 9-15 params each, all identical), so a record-only type parameter write on the master
    leaves every derived copy at the old value even when nothing is placed. An unreadable listing counts as derived (refuse)."""
    from . import fastquery as _fq
    try: rows = _fq.collect(src, cls='FamilySymbol', names=False)
    except Exception as x: raise EditError('could not list the symbols derived from type %d (%s): refused, nothing was changed' % (eid, type(x).__name__))
    out = []
    for r in rows:
        t = r.get('id')
        if not isinstance(t, int) or t == eid: continue
        try: m = _field64(ed, t, 'FamilySymbol.m_masterId')
        except (IndexError, KeyError): continue
        if m == eid: out.append(t)
    return out


SYMBOL_REF_BOOKKEEPING = {('FamSymSurrogate', 'm_elemId'), ('Family', 'first'), ('Family', 'm_elemId')}      # records that list every symbol (no geometry depends on the value)


def _symbol_referrers(src, eid):
    """{(class, field): n} of records naming FamilySymbol `eid` by id, outside bookkeeping. c4x-opusyears 149: the type_id census misses symbols used
    through other fields: profile symbols (WallSweep/BasicWallType/FloorAttributes/HandRailType/FasciaAttr... m_profileId), stair nosing profiles,
    room tags (RoomTag.m_symbolId: 221 refs on Snowdon HVAC 2024), view-type tags (Section/Grid/Level/ViewportAttributes), structural connection and
    duct/pipe routing fittings. Autodesk samples: every 'unused' symbol (2020 Residential 27, 2024 Structural 387, 2024 HVAC 70) is named by another record."""
    rr = os.path.expanduser('~/rvt-research')
    if rr not in sys.path: sys.path.insert(0, rr)
    import re as _re, rvt_xcache
    try: recs = rvt_xcache.get_x_ro(src)['recs']
    except Exception as x: raise EditError('could not list the records referring to type %d (%s): refused, nothing was changed' % (eid, type(x).__name__))
    needle = 'EID(%d)' % eid; pat = _re.compile(r'EID\((\d+)\)'); out = {}
    def walk(o, key, cls, e):
        if isinstance(o, dict):
            for k, v in o.items(): walk(v, k, cls, e)
        elif isinstance(o, (list, tuple)):
            for v in o: walk(v, key, cls, e)
        elif needle in str(o) and any(int(m) == eid for m in pat.findall(str(o))) and (cls, key) not in SYMBOL_REF_BOOKKEEPING:
            out[(cls, key)] = out.get((cls, key), 0) + 1
    for (e, c), r in recs.items():
        f = r.get('fields')
        if int(e) == eid or needle not in str(f): continue
        walk(f, None, str(c), int(e))
    return out


def _refuse_if_symbol_referenced(src, eid, what):
    if os.environ.get('RVTBALLET_TYPEPARAM_REFS') == '1': return      # research: measure with a strict twin
    refs = _symbol_referrers(src, eid)
    if refs:
        (c, k), n = max(refs.items(), key=lambda kv: kv[1])
        raise EditError('type %d is referred to by %d other record(s) (e.g. %s.%s): elements built from it (profiles, tags, stair nosings, routing fittings) would keep the old value after a %s; refused, nothing was changed' % (eid, sum(refs.values()), c, k, what))


def _refuse_if_derived_copies(ed, src, eid, what):
    if os.environ.get('RVTBALLET_TYPEPARAM_DERIVED') == '1': return      # research: measure what Revit does with the copies (strict twin)
    d = _derived_of(ed, src, eid)
    if d: raise EditError('type %d has %d derived symbol(s) (e.g. %d) that keep their own copy of its parameters: a %s on the master alone would leave them stale; refused, nothing was changed' % (eid, len(d), d[0], what))


def _type_users(ed, src, eid):
    """number of placed elements (family instances, tags, annotation symbols) whose type is `eid` or a symbol derived from it (FamilySymbol.m_masterId == eid).
    c4x-opusyears 120: set_type_num on a placed type was accepted (opt-in) and left every instance stale; an unreadable census counts as used (refuse)."""
    from . import fastquery as _fq
    tids = {}
    for c in ('FamilyInstance', 'IndependentTag', 'AnnotationSymbol', 'Mullion', 'Panel', 'TextNote', 'Wall', 'Floor', 'RoofBase', 'Ceiling', 'Railing', 'Stairs', 'Grid', 'Level', 'Viewport'):      # c4x-opusyears 143: host types (wall/floor/roof/ceiling) and datum/viewport types too      # c4x-opusyears 142: mullions are not listed under FamilyInstance (Commercial 2020 mullion type 28599: 0 vs 257)
        try: rows = _fq.collect(src, cls=c, names=False)
        except ValueError as x:
            if 'no schema class matches' in str(x): continue      # class absent from this file's schema: no users of that kind
            raise EditError('could not list the elements using type %d (%s): refused, nothing was changed' % (eid, x))
        except Exception as x: raise EditError('could not list the elements using type %d (%s): refused, nothing was changed' % (eid, type(x).__name__))
        for r in rows:
            t = r.get('type_id')
            if isinstance(t, int) and t > 0: tids[t] = tids.get(t, 0) + 1
    n = tids.get(eid, 0) + sum(1 for o in getattr(ed, '_batch_ops', ()) if o.get('op') == 'change_type' and o.get('type_eid') == eid)      # c4x-opusyears 139: a change_type in the same save makes the type placed
    for t, k in tids.items():
        if t == eid: continue
        try: m = _field64(ed, t, 'FamilySymbol.m_masterId')
        except (IndexError, KeyError): continue
        if m == eid: n += k
    return n


def _set_type_material(ed, src, o):
    """assign a material to a SYSTEM type whose material is the built-in field Symbol.m_renderStyleId (spec from Revit pair c1xmatas: SysMullionFamSym 378 Material 1075 -> 751, record differs only in that 8-byte id). Target must be a MaterialElem; family types with a NamedParam material use set_type_eid."""
    import re as _re, cfb as _cfb, struct
    try: fy = int(_re.search(r'(20[12]\d)', bytes(_cfb.CFB(open(src, 'rb').read()).streams()['BasicFileInfo'].data).decode('utf-16le', 'ignore')).group(1))
    except Exception: raise EditError('type material edit refused: cannot read the Revit version of the file')
    if fy not in (2024, 2025, 2026) and os.environ.get('RVTBALLET_TYPEMAT_ANY_YEAR') != '1': raise EditError('type material edit is only verified on Revit 2024/2025/2026 files (this file is %d): refused' % fy)
    try: tr = ed.g.e.trace(o['eid'])
    except Exception: raise EditError('element %d does not exist; nothing was changed' % o['eid'])
    log = tr[3]; n = [l for l in log if l[1] == 'Symbol.m_renderStyleId']
    if tr[2].get('class') == 'FamilySymbol':      # c4x-opusyears 190: same derived/master guards as set_type_num/set_type_eid (147): a derived symbol keeps its own copy of the master's values
        _mid = _field64(ed, o['eid'], 'FamilySymbol.m_masterId')
        if _mid is not None and not _noid(_mid): raise EditError('element %d is a derived symbol of type %d (FamilySymbol.m_masterId set): edit the master type instead; nothing was changed' % (o['eid'], _mid))
        _refuse_if_derived_copies(ed, src, o['eid'], 'type material edit')
    if len(n) != 1 or l_off(n[0]) is None: raise EditError('element %d has no single Symbol.m_renderStyleId material field; nothing was changed' % o['eid'])
    old = _eid_val(n[0][4])
    if old is None or old <= 0: raise EditError('element %d has no material assigned (%r); nothing was changed' % (o['eid'], n[0][4]))
    if old == o['target']: raise EditError('element %d already uses material %d' % (o['eid'], old))
    if any(l is not n[0] and str(l[4]).startswith('EID(') and _eid_val(l[4]) == old for l in log):      # c4x-opusyears 160: the header parent swap would drop a material another field still names
        raise EditError('element %d names material %d in another field too: the header parent list cannot follow a change of only one of them; refused, nothing was changed' % (o['eid'], old))
    try: cls = ed.g.e.trace(o['target'])[2].get('class')
    except Exception: raise EditError('target element %d does not exist; nothing was changed' % o['target'])
    if cls != 'MaterialElem': raise EditError('target %d is a %s, not a MaterialElem: refused' % (o['target'], cls))
    for _l in ed.g.e.trace(o['target'])[3]:      # c4x-opusyears 197: a material being deleted (moribund), locked, or owned by a view/family/unplaced owner is not one the Materials dialog offers; all 169 materials of the 2024 HVAC+Structural samples have these at default
        _f = _l[1].rsplit('.', 1)[-1]
        if _f in ('m_moribund', 'm_locked') and str(_l[4]) not in ('0', 'False'): raise EditError('target material %d has %s=%s (not a normal material): refused, nothing was changed' % (o['target'], _f, _l[4]))
        if _f in ('m_ownerDBViewId', 'm_unplacedOwnerId', 'm_famId'):
            _v = _eid_val(_l[4])
            if _v is not None and _v > 0 and not _noid(_v): raise EditError('target material %d is owned by element %d (%s): refused, nothing was changed' % (o['target'], _v, _f))
    w = n[0][3] - n[0][2]
    if w not in (4, 8) or (w == 4 and not 0 < o['target'] < 2 ** 31): raise EditError('unexpected material field width (or target id does not fit it); nothing was changed')
    ed._rec_edit(o['eid'], [(n[0][2], w, struct.pack('<Q' if w == 8 else '<I', o['target']))])
    _hdr_follow(ed, o['eid'], old, o['target'], 'set_type_material')      # c3x-opusjudge 2026-11-23: the old material stayed a header parent


def l_off(l): return l[2]


def _set_type_eid(ed, src, o):
    """re-point ONE element-id type parameter (NamedParam.m_elemId) of a FamilySymbol to another element of the same class. Spec from the Revit pair c1xeid (HVAC 2024, 'Arrow Type' 579117 -> 579118): every 8-byte id field of the record that carries the old id (the NamedParam value and the sub-instance descriptor copies) is rewritten; the writer restamps the record checksum. Refused unless exactly one NamedParam holds the pid."""
    import re as _re, cfb as _cfb, struct
    try: fy = int(_re.search(r'(20[12]\d)', bytes(_cfb.CFB(open(src, 'rb').read()).streams()['BasicFileInfo'].data).decode('utf-16le', 'ignore')).group(1))
    except Exception: raise EditError('type parameter edit refused: cannot read the Revit version of the file')
    if fy not in (2024, 2025, 2026) and os.environ.get('RVTBALLET_TYPEEID_ANY_YEAR') != '1': raise EditError('type parameter edit is only verified on Revit 2024/2025/2026 files (this file is %d): refused' % fy)
    tr = ed.g.e.trace(o['eid']); log = tr[3]
    if tr[2].get('class') != 'FamilySymbol': raise EditError('element %d is not a FamilySymbol (type); nothing was changed' % o['eid'])
    _mid = _field64(ed, o['eid'], 'FamilySymbol.m_masterId')
    if _mid is not None and not _noid(_mid): raise EditError('element %d is a derived symbol of type %d (FamilySymbol.m_masterId set): edit the master type instead; nothing was changed' % (o['eid'], _mid))
    _refuse_if_derived_copies(ed, src, o['eid'], 'type element-id parameter edit')
    _refuse_if_symbol_referenced(src, o['eid'], 'type element-id parameter edit')
    _refuse_non_type_family_param(src, o.get('pid'), o['eid'])
    n = [k for k, l in enumerate(log) if l[1] == 'NamedParam.m_paramId' and _eid_val(l[4]) == o['pid']]
    if len(n) != 1: raise EditError('element %d has %d NamedParam entries for parameter %d (need exactly 1)' % (o['eid'], len(n), o['pid']))
    k = n[0]; ev = [log[j] for j in range(max(k - 12, 0), min(k + 12, len(log))) if log[j][1] == 'NamedParam.m_elemId']
    if len(ev) != 1: raise EditError('parameter %d of element %d is not a plain element-id value; nothing was changed' % (o['pid'], o['eid']))
    old = _eid_val(ev[0][4])
    if old is None or old <= 0: raise EditError('the current value of parameter %d is not a valid element id (%r); nothing was changed' % (o['pid'], ev[0][4]))
    if o['target'] == o['eid']: raise EditError('target %d is the type being edited: a type parameter pointing at its own type is refused (severity-1 escape found 2026-11-30 on 2025 Structural 235367); nothing was changed' % o['target'])
    if old == o['target']: raise EditError('parameter %d of element %d already points at %d' % (o['pid'], o['eid'], old))
    _other = [l for l in log if l[1] == 'NamedParam.m_elemId' and l[2] != ev[0][2] and _eid_val(l[4]) == old]
    if _other: raise EditError('another element-id parameter of element %d also points at %d: the writer rewrites every copy of that id in the record, so it would change that parameter too; refused, nothing was changed' % (o['eid'], old))      # c4x-opusyears 159
    try: t_new, t_old = ed.g.e.trace(o['target'])[2].get('class'), ed.g.e.trace(old)[2].get('class')
    except Exception: raise EditError('target element %d does not exist (or the old one is not in this file); nothing was changed' % o['target'])
    if t_new != t_old: raise EditError('target %d is a %s but the parameter currently points at a %s: refused' % (o['target'], t_new, t_old))
    try:      # c3x-rvttype: the class alone is too coarse (a Section Marks symbol is a FamilySymbol like the Elevation Marks symbol the parameter points at): the category must match too
        from . import fastquery as _fq
        from .headercheck import _FQ
        with _FQ: z = _fq.scan(src, want_elements=True)['arrays']
        ix = {int(i): k for k, i in enumerate(z['id'])}
        c_new, c_old = int(z['cat'][ix[o['target']]]), int(z['cat'][ix[old]])
    except Exception: raise EditError('type parameter edit refused: cannot read the categories of target %d and of the current value %d; nothing was changed' % (o['target'], old))
    if c_new != c_old: raise EditError('target %d has category id %d but the parameter currently points at category id %d: refused' % (o['target'], c_new, c_old))
    if t_new == 'FamilySymbol':      # c4x-opusyears 189: the TARGET must be a user type too: a derived symbol (m_masterId set; 2024 Structural 1012378, Facades 1129217) is never offered by Revit, an in-place family's symbol belongs to one instance
        try: _tm, _to = _field64(ed, o['target'], 'FamilySymbol.m_masterId'), _field64(ed, o['target'], 'FamilySymbol.m_ownerInstanceId')
        except Exception as x: raise EditError('could not read whether target %d is a derived or in-place type (%s): refused, nothing was changed' % (o['target'], type(x).__name__))
        if _tm is not None and not _noid(_tm): raise EditError('target %d is a derived symbol of type %d (FamilySymbol.m_masterId set), not a user type: refused, nothing was changed' % (o['target'], _tm))
        if _to is not None and _to > 0 and not _noid(_to): raise EditError('target %d is the type of an in-place family (owned by instance %d): refused, nothing was changed' % (o['target'], _to))
    w = ev[0][3] - ev[0][2]      # c4x-opusyears 116: 4-byte ids on Revit 2020-2023 files (8 on 2024+); the year gate still refuses 2020-2023 writes by default
    if w not in (4, 8) or (w == 4 and not 0 < o['target'] < 2 ** 31): raise EditError('unexpected element-id field width %d (or target id does not fit it); nothing was changed' % w)
    nb = struct.pack('<Q' if w == 8 else '<I', o['target']); offs = {}
    for l in log:
        if l[1] in ('NamedParam.m_elemId', 'Identifier.m_id64') and l[3] - l[2] == w:
            v = _eid_val(l[4]) if l[1] == 'NamedParam.m_elemId' else int(str(l[4]))
            if v == old: offs[l[2]] = nb
    if ev[0][2] not in offs: raise EditError('internal: the parameter value field was not located; nothing was changed')
    ed._rec_edit(o['eid'], [(off, w, b) for off, b in sorted(offs.items())])
    _hdr_follow(ed, o['eid'], old, o['target'], 'set_type_eid')      # c3x-opusjudge 2026-11-23: Revit pair c1xeid swaps 579117 -> 579118 in m_deletion too; ours kept 579117


def _set_type_yesno(ed, src, o):
    """CREATE the never-set built-in Yes/No (Int) value 'Export Type to IFC' on a FamilySymbol. Spec from Revit pairs c1xyn8 (link type) and c1xyn9 (plain type): the null Int set pointer becomes the 6-byte class pointer and a new ParamValueSetInt [count 1][pid i64][i32] is inserted right after the Double set (or before CellList.m_cells when there is none). An existing Int set is refused (not witnessed)."""
    import re as _re, cfb as _cfb, struct, rvt_xcache
    try: fy = int(_re.search(r'(20[12]\d)', bytes(_cfb.CFB(open(src, 'rb').read()).streams()['BasicFileInfo'].data).decode('utf-16le', 'ignore')).group(1))
    except Exception: raise EditError('yes/no create refused: cannot read the Revit version of the file')
    if fy != 2024: raise EditError('yes/no create is only verified on Revit 2024 files (this file is %d): refused' % fy)
    tr = ed.g.e.trace(o['eid']); log = tr[3]
    if tr[2].get('class') not in ('FamilySymbol', 'SysMullionFamSym'): raise EditError('element %d is not a type symbol (class %s); nothing was changed' % (o['eid'], tr[2].get('class')))
    L = {l[1]: l for l in log}
    ptr = L.get('Element.m_pParamValueSetInt'); dbl = L.get('ParamValueSetDouble.m_paramSet'); cl = L.get('CellList.m_cells')
    if 'ParamValueSetInt.m_paramSet' in L:
        # c1xyn11 pair (Revit 2024, type 378, 1 -> 0): editing an existing Int set is an in-place 4-byte patch of ParamValueInt.m_value, record length and header unchanged
        vi = [i for i, l in enumerate(log) if l[1] == 'ParamValueInt.m_paramId']
        if len(vi) != 1 or _eid_val(log[vi[0]][4]) != o['pid'] or vi[0] + 1 >= len(log) or log[vi[0] + 1][1] != 'ParamValueInt.m_value' or log[vi[0] + 1][3] - log[vi[0] + 1][2] != 4:
            raise EditError('element %d has an Int value set that is not exactly one known Yes/No value; nothing was changed' % o['eid'])
        v = log[vi[0] + 1]
        ed._rec_edit(o['eid'], [(v[2], 4, struct.pack('<i', o['value']))])
        return

    if not ptr or ptr[3] - ptr[2] != 4 or bytes(ed.g.bj[ptr[2]:ptr[3]]) != b'\0\0\0\0' or not (dbl or cl): raise EditError('element %d has no known place to create an Int set; nothing was changed' % o['eid'])
    tag = None
    for k2 in rvt_xcache.get_x(src)['recs']:
        e2 = k2[0] if isinstance(k2, tuple) else k2
        try: l2 = {l[1]: l for l in ed.g.e.trace(e2)[3]}.get('Element.m_pParamValueSetInt')
        except Exception: continue
        if l2 and l2[3] - l2[2] == 6: tag = bytes(ed.g.bj[l2[2]:l2[3]]); break
    if not tag: raise EditError('no element carries an Int set pointer to copy the class tag from; nothing was changed')
    at = dbl[3] if dbl else cl[2]
    ed._rec_edit(o['eid'], [(ptr[2], 4, tag), (at, 0, struct.pack('<IQi', 1, o['pid'] % (1 << 64), o['value']))])


def _check_wall_height_pid(o, pid, log):
    """c3x-rvtmatrix 2026-11-14 (Revit VM, 2024 Structural wall): the reader names pid -1001105 'Unconnected Height', but a wall that also stores -1001101 reads its Unconnected Height from THAT value in Revit; writing -1001105 saved cleanly, passed the offline read-back and was ignored by Revit (76.75 stayed). Refused until the VM settles which id is the live one."""
    if pid == -1001105 and o.get('kind') == 'Double' and any(l[1] == 'ParamValueDouble.m_paramId' and _eid_val(l[4]) == -1001101 for l in log):
        raise EditError('Unconnected Height on element %d is stored under two ids (-1001105 and -1001101) and Revit reads the other one: an edit of the first is ignored by Revit; refused (give pid -1001101 explicitly); nothing was changed' % o['eid'])


_SETNUM_GEOM_CLASSES = ('Floor', 'SWall', 'ArcWall', 'Wall')


FAMILY_FORM_CLASSES = ('ExtrusionElem', 'BlendElem', 'SweepElem', 'SweptBlendElem', 'RevolutionElem', 'RevolveElem', 'GenSweep')      # family solids/voids whose Start/End/Angle parameters drive stored geometry


def _setnum_geom_class(cls):
    """Floors, walls, ceilings and roofs (any class name containing Ceiling or Roof): their offset/thickness/fascia numbers drive stored geometry (c4x-rvtdiff 2026-11-16: floor and wall verified stale in the Revit VM; ceiling and roof by analogy, ledger PASS rows compared only the parameter readback)"""
    if cls.endswith(('Type', 'Attributes', 'Attr', 'Sym')): return False      # type/attribute elements are edited through the type ops (set_type_num, VM-verified), not here
    return cls in _SETNUM_GEOM_CLASSES or any(k in cls for k in ('Ceiling', 'Roof', 'Wall', 'Sweep', 'Floor', 'Railing', 'Opening'))      # Opening: c3x-opusjudge 292 (Autodesk Structural 2026 ShaftOpening 768961 Top Offset accepted; shaft offsets/height decide which floors it cuts)      # SweepHost (wall sweeps/reveals: offsets), CurtainWall, ProfileRoof, ...: instance classes found by the Double-storing class scan of Structural/Facades 2024      # classes whose Double parameters drive stored geometry that Revit regenerates


def _int_enum_guard(o, pid, vn):
    """c3x-opusjudge 2026-11-28 (Autodesk Facades 2026, roofs 1247078..1248098): a BUILT-IN Int parameter is often a choice list whose codes are not
    0..n (Rafter Cut stores 33615 on all 6 roofs); the writer stored 0 there unchecked. Built-in (negative id) Int writes are accepted only for the
    VM-measured choice lists (ENUM_INT_RANGE, Discipline, checked in validate_op) or as a 0/1 toggle with a 0/1 old value; user/shared parameters
    (positive ids) keep any 32-bit value. RVTBALLET_INT_UNMEASURED=1 switches this off for research."""
    if o.get('kind') != 'Int' or pid is None or pid >= 0 or os.environ.get('RVTBALLET_INT_UNMEASURED') == '1': return
    if o.get('param') in ENUM_INT_RANGE or o.get('param') == 'Discipline': return
    import re as _re
    _nums = _re.findall(r'-?\d+', str(vn[4])) if len(vn) > 4 else []
    old = vn[4] if len(vn) > 4 and isinstance(vn[4], int) else int(_nums[0]) if len(_nums) == 1 else None      # trace values are text; ambiguous -> None -> refused
    if old in (0, 1) and o['value'] in (0, 1): return
    raise EditError('parameter %s on element %d is a built-in whole-number parameter whose stored value (%r) is not a 0/1 toggle: it is most likely a choice list with Revit-internal codes, and no valid range has been measured in Revit for it; writing %r could store a choice Revit does not know. Refused, nothing was changed' % (o.get('param') or pid, o['eid'], old, o['value']))


def _set_num_by_pid(ed, o):
    """overwrite the stored Double/Int value of ONE parameter (exact entry, not rvtedit.set_num's 'previous value within 8 entries', which edits the neighbouring Int for every Int but the first)"""
    import struct
    pid = _resolve_pid(ed, o); log = ed.g.e.trace(o['eid'])[3]
    if pid in PID_UNEXPOSED: raise EditError('parameter %r (id %d) on element %d is a span direction symbol extent: Revit does not show this stored value (Revit 2026 readback census), so the edit would be accepted yet have no effect; nothing was changed' % (o.get('param'), pid, o['eid']))      # c3x-opusjudge 294 (by-name path)
    _check_wall_height_pid(o, pid, log)
    if isinstance(pid, int) and pid > 0:      # c4x-opusyears 175: family (positive-id) parameter on an instance: refuse formula-driven / reporting ones
        rr = os.path.expanduser('~/rvt-research')
        if rr not in sys.path: sys.path.insert(0, rr)
        import rvt_xcache
        try: _recs = rvt_xcache.get_x_ro(ed.src)['recs']
        except Exception as x: raise EditError('could not read the family parameter definitions (%s) to check parameter %d for a formula: refused, nothing was changed' % (type(x).__name__, pid))
        _refuse_formula_param(_recs, pid, o.get('param'))
        if os.environ.get('RVTBALLET_SETNUM_NESTED') != '1': _refuse_nested_family_param(_recs, o['eid'], pid)      # research bypass only
    _cu = CLASS_UNEXPOSED.get(ed.g.e.trace(o['eid'])[2].get('class') or '', ())
    if (ed.g.e.trace(o['eid'])[2].get('class') or '') in NUM_CLASS_UNMEASURED and os.environ.get('RVTBALLET_NUM_UNMEASURED') != '1': raise EditError('element %d is a %s (Copy/Monitor settings): no Revit readback has measured whether or where Revit shows these stored numbers, so the edit could be accepted yet have no visible effect or change a later Copy/Monitor run; refused, nothing was changed' % (o['eid'], ed.g.e.trace(o['eid'])[2].get('class')))
    if _cu is None or o.get('param') in _cu: raise EditError('parameter %r is stored on element %d (%s) but Revit does not show this stored value for that kind of element (measured in Revit 2026): the edit would be accepted yet have no effect; nothing was changed' % (o.get('param') or pid, o['eid'], ed.g.e.trace(o['eid'])[2].get('class')))
    if any(l[1] == 'DimensionStyle.m_dimensionStyleType' for l in log) and any(l[1] == 'SymbolInfo.m_name' and str(l[4]).startswith('SecretInternal') for l in log):      # c3x-opusjudge 250 (Revit 2023 readback, rst_basic 2023 DimensionStyle 288 'SecretInternalRadDimStyle...': all 8 stored Doubles 'parameter missing', even Width Factor; Revit's internal styles are not exposed)
        raise EditError('element %d is one of Revit\'s internal dimension styles (SecretInternal...): Revit does not expose its parameters, so the edit would be accepted yet have no effect; nothing was changed' % o['eid'])
    _st = [int(l[4]) for l in log if l[1] == 'DimensionStyle.m_dimensionStyleType' and str(l[4]).lstrip('-').isdigit()]      # trace values are text
    if _st and o.get('param') in (DIMSTYLE_UNEXPOSED[_st[0]] if _st[0] in DIMSTYLE_UNEXPOSED else {o.get('param')} - DIMSTYLE_UNMEASURED_OK): raise EditError('parameter %r is stored on dimension style %d but Revit does not show it for this kind of dimension style, or it is not measured for this kind (style type %d, Revit 2026 readback census): the edit would be accepted yet have no effect; nothing was changed' % (o['param'], o['eid'], _st[0]))
    if o.get('kind') == 'Int' and (ed.g.e.trace(o['eid'])[2].get('class') or '') == 'Level':      # c1x-rvttype 2026-11-16 (Revit 2024 pair c1xlvl3, Structural Level 329 Building Story Yes -> No: the Level record is unchanged, element 13 grows by 20 bytes and 2 id tables change): not an in-place int patch
        raise EditError('element %d is a Level: its integer parameters (e.g. Building Story) are stored outside the level record (Revit grows element 13 and updates id tables), a bare write would not match; refused, nothing was changed' % o['eid'])
    _cls0 = ed.g.e.trace(o['eid'])[2].get('class') or ''
    if _cls0.endswith(('Sym', 'Symbol', 'Type', 'Attributes', 'Attr')) and os.environ.get('RVTBALLET_TYPENUM_PLACED') != '1':      # c4x-opusyears 142: a number on a TYPE drives every placed element of that type (mullion width, text width factor); same rule as set_type_num (3b4a79f)
        n_used = _type_users(ed, ed.src, o['eid'])
        if n_used: raise EditError('element %d is a type (%s) used by %d placed element(s): Revit rebuilds them from this value, a bare write leaves them at the old geometry; refused, nothing was changed' % (o['eid'], _cls0, n_used))
    if os.environ.get('RVTBALLET_SETNUM_GEOM') != '1' and (ed.g.e.trace(o['eid'])[2].get('class') or '') in FAMILY_FORM_CLASSES:      # c3x-opusjudge 269 (Autodesk 2026 sample family, ExtrusionElem 82 'Extrusion End' 1.4993 -> 1.6: set_num accepted, saved, opened clean with readback 1.6, but the stored solid (Z item/header) stays at the old end and Revit's own twin of the edit fails 'Constraints are not satisfied' on the locked labelled dims 442/472 and ref plane 47)
        raise EditError('element %d is a family form (%s): its numbers drive the stored solid and may be locked by dimensions/constraints that Revit re-solves; a bare parameter write leaves the solid at the old size and can contradict the constraints, so it is refused (use rfa_set_extrusion_end / rfa_set_extrusion_start for an unconstrained extrusion); nothing was changed' % (o['eid'], ed.g.e.trace(o['eid'])[2].get('class')))
    if o.get('kind') == 'Double' and os.environ.get('RVTBALLET_SETNUM_GEOM') != '1' and _setnum_geom_class(ed.g.e.trace(o['eid'])[2].get('class') or ''):      # c4x-rvtdiff 2026-11-16 (walls: Revit VM elemhash, Structural 2024 wall 585072 Top Offset 0 -> 2: Unconnected Height reads 78.75 but Area 780.29 and Volume 645.19 are unchanged) (Revit VM, Snowdon Structural 2024 floor 621720 Height Offset From Level 0 -> 1.5): the saved file reads Height Offset 1.5 but Elevation at Bottom/Top stay 5.0/5.5 (a Revit-made change gives 6.5/7.0: Floor.m_bottom/m_top and 5 Plane.m_origin shift with the parameter); a bare parameter write leaves stale geometry
        raise EditError('element %d is a floor, wall, ceiling or roof (or an opening/shaft): its offset/dimension parameters drive stored geometry (Floor.m_bottom/m_top and the sketch planes) that Revit regenerates; a bare parameter write leaves the geometry at the old position, so it is refused (RVTBALLET_SETNUM_GEOM=1 to force); nothing was changed' % o['eid'])
    for l in log:
        if l[1] == 'ParamValue%s.m_paramId' % o['kind'] and _eid_val(l[4]) == pid:
            vn = _value_entry(log, o['kind'], l)
            if vn is None: break
            _int_enum_guard(o, pid, vn)
            nb = struct.pack('<d' if o['kind'] == 'Double' else '<i', o['value'])
            if len(nb) != vn[3] - vn[2]: raise AssertionError('value size mismatch')
            ed._rec_edit(o['eid'], [(vn[2], vn[3] - vn[2], nb)]); return
    raise KeyError('param %d (%s) not stored on %d' % (pid, o['kind'], o['eid']))


NAME_FORBIDDEN = set('\\:{}[]|;<>?`~')


def _nk(x):
    return __import__('unicodedata').normalize('NFC', x.strip()).casefold()      # c5x-rvtread: NFC and NFD spellings of one name are duplicates


def _check_element_name(v):
    """Revit refuses empty names and names with any of \\ : { } [ ] | ; < > ? ` ~ for levels, grids, views and types; the writer used to save them (c5x-rvtread)"""
    bad = sorted(set(v) & NAME_FORBIDDEN)
    if not v.strip(): raise EditError('a name must not be empty; nothing was changed')
    if v != v.strip(): raise EditError('a name must not start or end with a space (Revit trims or rejects it, not VM-verified); nothing was changed')
    if set(v) == {'.'}: raise EditError('a name made only of dots is refused (Revit behaviour unverified); nothing was changed')
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in v): raise EditError('a name must not contain control characters (newline, tab, ...); nothing was changed')
    if any(__import__('unicodedata').category(ch) in ('Cs', 'Zl', 'Zp', 'Co', 'Cn') for ch in v): raise EditError('a name must not contain lone surrogates, line/paragraph separators or unassigned/private-use characters; nothing was changed')      # lone surrogate cannot be encoded as UTF-16 at all
    if any(__import__('unicodedata').category(ch) == 'Cf' for ch in v): raise EditError('a name must not contain invisible format characters (BOM, zero-width, bidi override); nothing was changed')      # c5x-rvtread: spoofing/duplicate-lookalike names; Revit VM verdict on these not taken, refusal is conservative
    if any(ord(ch) > 0xFFFF for ch in v): raise EditError('characters outside the Basic Multilingual Plane (emoji, rare CJK) are not supported in names yet (same rule as string values); nothing was changed')
    if len(v) > 255: raise EditError('a name is limited to 255 characters here (conservative; Revit limits are not VM-verified above that); nothing was changed')
    if bad: raise EditError('name contains characters Revit does not allow in names (%s); nothing was changed' % ' '.join(bad))


def _check_batch_names(ops):
    """two renames of one batch onto the same name (same field, case-insensitive) would create a duplicate that the per-op check on the source cannot see (c5x-rvtread); conservative: also refuses a Level and a Grid sharing a name"""
    seen = {}
    for o in ops:
        if o.get('op') == 'set_string' and o.get('field') in ('DatumPlane.m_text', 'DBView.m_viewName', 'SymbolInfo.m_name', FAMNAME_FIELD) and o.get('pid') is None:      # c4x-opusyears 174: type/family renames too (two types renamed onto one new name in one save passed both per-op checks)
            k = (o['field'], _nk(o['value']))
            if k in seen and seen[k] != o['eid']: raise EditError('elements %d and %d would get the same name %r in one save: Revit does not allow duplicate names; nothing was changed' % (seen[k], o['eid'], o['value']))
            seen[k] = o['eid']


def _check_datum_name_unique(src, o):
    """Revit does not allow two Levels, two Grids or two views of one kind with the same name (case-insensitive): refuse a rename onto a sibling's name (c5x-rvtread; the writer used to save it). Views: same class (DBViewPlan, DBViewSection, ...), conservative"""
    import rvt_entities
    fld, pre = ('m_viewName', ('DBView',)) if o['field'] == 'DBView.m_viewName' else ('m_text', ('Level', 'Grid'))
    r = rvt_entities.extract(src, slim=lambda c: c.startswith(pre))
    mine = [k for k in r['recs'] if k[0] == o['eid'] and k[1].startswith(pre)]
    if not mine: return
    new = _nk(o['value'])
    for k, v in r['recs'].items():
        if k[1] == mine[0][1] and k[0] != o['eid'] and _nk(str(v.get('fields', {}).get(fld, ''))) == new:
            raise EditError('a %s named %r already exists (element %d): Revit does not allow duplicate names; nothing was changed' % (k[1], o['value'], k[0]))


# c7x-opusyears 2026-11-24: type classes whose SymbolInfo.m_name rename passed the full-readback Revit judge (FamilySymbol 2020-2026, FamSymSurrogate 2024/2026,
# SysMullionFamSym 2021-2023, Family 2025). Other ElementType classes can own dependents named after them: j76 (2020 rst_basic) renamed LeaderStyle 234 and Revit
# renamed its GStyleElem 236 too, which our file kept stale. Refuse the rest until a class has its own VM witness (RVTBALLET_TYPERENAME_ANY=1: research only).
TYPE_RENAME_CLASSES = frozenset(('FamilySymbol', 'FamSymSurrogate', 'SysMullionFamSym', 'Family'))


def _check_type_rename_class(ed, o):
    if os.environ.get('RVTBALLET_TYPERENAME_ANY') == '1': return
    try: cls = ed.g.e.trace(o['eid'])[2].get('class')
    except Exception: return      # element lookup errors are reported by the edit itself
    if cls not in TYPE_RENAME_CLASSES:
        raise EditError('type %d is a %s: renaming this kind of type is not Revit-verified (Revit may rename dependent styles with it, e.g. an arrowhead LeaderStyle and its graphics style); refused, nothing changed' % (o['eid'], cls))


def _check_symbol_name_unique(src, o):
    """Revit does not allow two types of one family with the same name (case-insensitive): refuse a type rename onto a sibling's name (c5x-rvtread item 20). Uses the reader's FamilySymbol 'Type Name'/'Family Name'; when the reader does not expose that symbol (2024 template, other classes) nothing is checked here."""
    import sys, os
    for pth in ('~/rvt-research', '~/rvt-research/write-lab'):
        if os.path.expanduser(pth) not in sys.path: sys.path.insert(0, os.path.expanduser(pth))
    try:
        from . import save as _sv; P = _sv._read_params(open(src, 'rb').read())
    except Exception as x: raise EditError('cannot read the type names of this file to check for a duplicate (%s): rename refused, nothing was changed' % str(x)[:80])      # c4x-opusyears 171: was fail-open
    me = P.get(o['eid'])
    if not isinstance(me, dict) or me.get('class') != 'FamilySymbol': return
    fam = (me.get('params') or {}).get('Family Name')
    if fam is None: return
    new = _nk(o['value'])
    for e, d in P.items():
        if e != o['eid'] and isinstance(d, dict) and d.get('class') == 'FamilySymbol':
            q = d.get('params') or {}
            if q.get('Family Name') == fam and _nk(str(q.get('Type Name', ''))) == new:
                raise EditError('type %r already exists in family %r (element %d): Revit does not allow duplicate type names; nothing was changed' % (o['value'], fam, e))


def _check_typeclass_name_unique(ed, src, o):
    """c4x-opusyears 166: TYPE_RENAME_CLASSES also allows SysMullionFamSym, FamSymSurrogate and Family renames, but _check_symbol_name_unique only
    covers FamilySymbol, so a rename onto a sibling's name was written (Revit does not allow duplicate type or family names). Conservative: refuse a
    rename onto the name of any other record of the same class (FamSymSurrogate: same m_categoryId; their family link is not decoded here, so a name
    used by a type of another family in that category is refused too), case-insensitive. Unreadable names refuse (fail closed)."""
    try: cls = ed.g.e.trace(o['eid'])[2].get('class')
    except Exception: return      # element lookup errors are reported by the edit itself
    if cls not in ('SysMullionFamSym', 'FamSymSurrogate', 'Family'): return
    import sys
    for pth in ('~/rvt-research', '~/rvt-research/write-lab'):
        if os.path.expanduser(pth) not in sys.path: sys.path.insert(0, os.path.expanduser(pth))
    def name(f):      # Family / FamSymSurrogate: m_name; SysMullionFamSym: m_symbolInfo.obj.m_name (2021 Construction template 407 '50 x 150mm')
        n = f.get('m_name')
        if n is None and isinstance(f.get('m_symbolInfo'), dict): n = (f['m_symbolInfo'].get('obj') or {}).get('m_name')
        return n
    try:
        import rvt_xcache      # lists every record class (rvt_entities skipped SysMullionFamSym: the VM-PASS mullion rename 407 was refused as 'not listed')
        recs = rvt_xcache.get_x(src)['recs']
        mine = [v.get('fields', {}) for k, v in recs.items() if k[0] == o['eid'] and k[1] == cls]
        if not mine or name(mine[0]) is None: raise LookupError('element or its name not listed')
    except Exception as x: raise EditError('cannot list the other %s names of this file to check for a duplicate (%s): rename refused, nothing was changed' % (cls, str(x)[:80]))
    cat = mine[0].get('m_categoryId'); new = _nk(o['value'])
    for k, v in recs.items():
        f = v.get('fields', {})
        if k[1] != cls or k[0] == o['eid'] or (cls == 'FamSymSurrogate' and f.get('m_categoryId') != cat): continue
        if _nk(str(name(f) or '')) == new:
            raise EditError('a %s named %r already exists (element %d): Revit does not allow duplicate type or family names; nothing was changed' % (cls, o['value'], k[0]))


_NONE_EIDS = ('None', 'EID(18446744073709551615)', 'EID(4294967295)', 'EID(-1)')


COPAIR_YEARS = (2020, 2021, 2022, 2023, 2024, 2025, 2026)      # c4x-opusyears 208/209/210: co-rename strict VM twin PASS 2020 rst_basic 975202, 2021-2023 Construction template 407, 2024 Structural 378, 2025/2026 Construction template 407, 2026 Structural 378


def _copair_on(ed):
    """co-rename of a type and its FamSymSurrogate: default on for the VM-proven years, RVTBALLET_RENAME_COPAIR=1 forces it on (any year), =0 off"""
    v = os.environ.get('RVTBALLET_RENAME_COPAIR')
    if v in ('0', '1'): return v == '1'
    try: return _src_year(ed.src) in COPAIR_YEARS
    except Exception: return False


def _copair_split_ops(probe, src, ops):
    """c4x-opusyears 213 (opt-in RVTBALLET_RENAME_COPAIR_SPLIT=1, no VM proof yet): on 2025 samples the type and its FamSymSurrogate live in
    different partitions (census 212: 2025 HVAC 96/96, Structural 468/468 split), so the same-partition co-rename refuses every rename.
    Add the surrogate rename as its own op so the per-partition passes rewrite both records in one save. Same pairing rules as
    _check_rename_surrogate_pair (m_partitionSurrogateId <-> m_elemId, names equal); anything else is left to that check (fail closed)."""
    out = list(ops)
    if not any(o.get('op') == 'set_string' and o.get('field') == 'SymbolInfo.m_name' for o in ops) or not _copair_on(probe): return out
    for pth in ('~/rvt-research', '~/rvt-research/write-lab'):
        if os.path.expanduser(pth) not in sys.path: sys.path.insert(0, os.path.expanduser(pth))
    import rvt_xcache
    recs = rvt_xcache.get_x(src)['recs']
    for o in ops:
        if not (o.get('op') == 'set_string' and o.get('field') == 'SymbolInfo.m_name'): continue
        for k, v in recs.items():
            f = v.get('fields', {}); ps = str(f.get('m_partitionSurrogateId', 'None'))
            if k[0] != o['eid'] or k[1] not in ('FamilySymbol', 'SysMullionFamSym') or ps in _NONE_EIDS: continue
            sid = int(ps[4:-1]); sf = [w.get('fields', {}) for kk, w in recs.items() if kk[0] == sid and kk[1] == 'FamSymSurrogate']
            if not (len(sf) == 1 and str(sf[0].get('m_elemId')) == 'EID(%d)' % o['eid'] and sf[0].get('m_name') == ((f.get('m_symbolInfo') or {}).get('obj') or {}).get('m_name')): continue
            try: same = probe.g.e.trace(sid)[0] == probe.g.e.trace(o['eid'])[0]
            except Exception: continue
            if same: continue
            o.setdefault('_copair_split', []).append(sid)
            out.append({'op': 'set_string', 'eid': sid, 'field': 'FamilySurrogateBase.m_name', 'value': o['value'], 'match': None, '_surrogate_of': o['eid']})
    return out


def _check_family_rename(ed, src, o):
    """c4x-opusyears 237: Revit renames a loadable family in exactly two records, FamilyBase.m_name of the Family and FamilySurrogateBase.m_name of
    its FamilySurrogate (strict twin j237 2025 template 299184/299518: decoded name holders and raw UTF-16 counts identical to Revit's own twin; the
    family type table, m_seekItemId and m_path keep the old text in Revit's file too). Refuse anything else: not a Family record, in-place or ad-hoc
    family, no single same-partition surrogate pointing back with the same name, a second surrogate, or a name another family already has
    (case-insensitive, whole file). Returns (surrogate id, old name). Fails closed when the records cannot be listed."""
    import sys
    for pth in ('~/rvt-research', '~/rvt-research/write-lab'):
        if os.path.expanduser(pth) not in sys.path: sys.path.insert(0, os.path.expanduser(pth))
    try:
        import rvt_xcache
        recs = rvt_xcache.get_x(src)['recs']
    except Exception as x: raise EditError('cannot list the family records of this file to check the rename (%s): rename refused, nothing was changed' % str(x)[:80])
    fam = [v.get('fields', {}) for k, v in recs.items() if k[0] == o['eid'] and k[1] == 'Family']
    if len(fam) != 1 or any(k[0] == o['eid'] and k[1] != 'Family' for k in recs): raise EditError('element %d is not a loadable family (FamilyBase.m_name renames families only): nothing was changed' % o['eid'])
    f = fam[0]; old = f.get('m_name')
    if not isinstance(old, str) or not old: raise EditError('family %d has no readable name: rename refused, nothing was changed' % o['eid'])
    if str(f.get('m_inPlace')) != '0' or ('m_bAdHoc' in f and str(f.get('m_bAdHoc')) != '0') or ('m_bAdHoc' not in f and 'm_classificationDescription' not in f): raise EditError('family %d is an in-place or ad-hoc family: renaming it is not supported, nothing was changed' % o['eid'])
    ps = str(f.get('m_surrogateId', 'None'))
    if ps in _NONE_EIDS or not ps.startswith('EID('): raise EditError('family %d has no surrogate record: rename not supported (every proven family has one), nothing was changed' % o['eid'])
    sid = int(ps[4:-1]); me = 'EID(%d)' % o['eid']
    sur = [v.get('fields', {}) for k, v in recs.items() if k[0] == sid and k[1] == 'FamilySurrogate']
    back = [k[0] for k, v in recs.items() if k[1] in ('FamilySurrogate', 'FamSymSurrogate') and str(v.get('fields', {}).get('m_elemId')) == me]
    if len(sur) != 1 or str(sur[0].get('m_elemId')) != me or sur[0].get('m_name') != old or back != [sid]:
        raise EditError('family %d: its surrogate record %d does not mirror it exactly (pointer, name or a second surrogate): rename refused, nothing was changed' % (o['eid'], sid))
    if ed.g.e.trace(sid)[0] != ed.g.e.trace(o['eid'])[0]: raise EditError('family %d and its surrogate %d live in different partitions: rename not supported, nothing was changed' % (o['eid'], sid))
    new = _nk(o['value'])
    for k, v in recs.items():
        if k[1] in ('Family', 'FamilySurrogate') and k[0] not in (o['eid'], sid) and _nk(str(v.get('fields', {}).get('m_name', ''))) == new:
            raise EditError('a family named %r already exists (element %d): Revit does not allow duplicate family names; nothing was changed' % (o['value'], k[0]))
    if o.get('match') is not None and o['match'] != old: raise EditError('family %d is named %r, not %r: nothing was changed' % (o['eid'], old, o['match']))
    return sid, old


def _check_rename_surrogate_pair(ed, src, o):
    """c4x-opusyears 202: a type or family can have a partition surrogate record that mirrors its name (SysMullionFamSym/FamilySymbol
    m_partitionSurrogateId -> FamSymSurrogate whose m_elemId points back; Family <- FamilySurrogate.m_elemId). Revit renames both (strict twin
    j202, 2024: rename of mullion type 378 also renamed FamSymSurrogate 379); our rename rewrites only one record and leaves the other stale.
    Refuse until a co-rename is VM-proven. Fail closed when the records cannot be listed. RVTBALLET_RENAME_SURROGATE_STALE=1: research only."""
    if os.environ.get('RVTBALLET_RENAME_SURROGATE_STALE') == '1': return
    import sys
    for pth in ('~/rvt-research', '~/rvt-research/write-lab'):
        if os.path.expanduser(pth) not in sys.path: sys.path.insert(0, os.path.expanduser(pth))
    try:
        import rvt_xcache
        recs = rvt_xcache.get_x(src)['recs']
        mine = [(k[1], v.get('fields', {})) for k, v in recs.items() if k[0] == o['eid']]
        if not mine: raise LookupError('element not listed')
    except Exception as x: raise EditError('cannot list the surrogate records of this file to check the rename (%s): rename refused, nothing was changed' % str(x)[:80])
    me = 'EID(%d)' % o['eid']
    for cls, f in mine:
        ps = str(f.get('m_partitionSurrogateId', 'None'))
        if ps not in _NONE_EIDS and _copair_on(ed) and cls in ('FamilySymbol', 'SysMullionFamSym'):
            sid = int(ps[4:-1]); sf = [v.get('fields', {}) for k, v in recs.items() if k[0] == sid and k[1] == 'FamSymSurrogate']
            if len(sf) == 1 and str(sf[0].get('m_elemId')) == me and (sf[0].get('m_name') == ((f.get('m_symbolInfo') or {}).get('obj') or {}).get('m_name') or (sid in o.get('_copair_split', ()) and sf[0].get('m_name') == o['value'])):
                o.setdefault('_copair', []).append(sid); continue      # opt-in co-rename (Revit renames both): the caller rewrites FamilySurrogateBase.m_name of sid too
        if ps not in _NONE_EIDS:
            raise EditError('type %d (%s) has a partition surrogate record %s that mirrors its name; Revit renames both and only one would be rewritten: rename refused, nothing was changed' % (o['eid'], cls, ps[4:-1]))
        if cls in ('FamSymSurrogate', 'FamilySurrogate'):
            t = str(f.get('m_elemId', 'None'))
            if t not in _NONE_EIDS and any(k[0] == int(t[4:-1]) and k[1] not in ('FamSymSurrogate', 'FamilySurrogate') for k in recs):
                raise EditError('%s %d mirrors the name of element %s in this file; Revit renames both and only one would be rewritten: rename refused, nothing was changed' % (cls, o['eid'], t[4:-1]))
    for k, v in recs.items():
        if k[1] in ('FamSymSurrogate', 'FamilySurrogate') and k[0] != o['eid'] and k[0] not in o.get('_copair', ()) and str(v.get('fields', {}).get('m_elemId')) == me:
            raise EditError('element %d has a %s record %d that mirrors its name; Revit renames both and only one would be rewritten: rename refused, nothing was changed' % (o['eid'], k[1], k[0]))


def _full_astr(ed, vn):
    """full text of an AString value entry (the decoder trace keeps only str(value)[:60]); falls back to the 60-char preview when the bytes do not decode as count + UTF-16"""
    import struct
    try:
        n = struct.unpack_from('<I', ed.g.bj, vn[2])[0]
        if vn[3] - vn[2] == 4 + 2 * n: return bytes(ed.g.bj[vn[2] + 4:vn[3]]).decode('utf-16le')
    except Exception: pass
    return vn[4]


_CREATE_BIP = {'Comments': -1010106, 'Mark': -1001203}      # built-in ids as Revit 2024 reported them in the creation witnesses (c4xcm1/cm2 Comments, c4xcm10 Mark)


def _create_astring(ed, o):
    """c4x-rvtmatrix items 141-154: create the never-set string parameter Comments the way Revit does (3 byte-exact Revit witnesses, Revit 2024 + 2026 VM open and readback). The element's null Element.m_pParamValueSetAString pointer becomes ffffffff + u16 tag (tag = the single value shared by all AString sets of the file), and a set object (u32 1, i64 id, u32 nchars, UTF-16) is inserted after the Double/Int set objects. Refused: an element that already has a string set, one without a Double/Int set (no witnessed anchor), one with an ElementId set (order not witnessed), a file without exactly one tag."""
    import struct, collections, rvt_xcache
    if not o['value']: raise EditError('element %d: creating %s with an empty value is not supported (Revit never stores an empty new string parameter; witnesses used non-empty text); nothing was changed' % (o['eid'], o['param']))
    log = ed.g.e.trace(o['eid'])[3]
    ptr = [l for l in log if l[1] == 'Element.m_pParamValueSetAString']
    if len(ptr) != 1 or bytes(ed.g.bj[ptr[0][2]:ptr[0][3]]) != b'\0\0\0\0': raise EditError('element %d: cannot create parameter Comments (it already has string parameters or the layout is not the witnessed one); nothing was changed' % o['eid'])
    sets = {l[1][len('ParamValueSet'):-len('.m_paramSet')]: l for l in log if l[1].startswith('ParamValueSet') and l[1].endswith('.m_paramSet')}
    before = [sets[n] for n in ('Double', 'Int') if n in sets]
    if not before or 'ElementId' in sets: raise EditError('element %d: creating Comments is only supported on elements with a Double or Int parameter set and no ElementId set (the only layouts Revit witnessed); nothing was changed' % o['eid'])
    c = collections.Counter()
    for k, r in rvt_xcache.get_x(ed.src)['recs'].items():
        v = (r.get('fields') or {}).get('m_pParamValueSetAString')
        if isinstance(v, dict) and v.get('handle') == 4294967295 and 'ptr' in v: c[v['ptr']] += 1
    if len(c) != 1: raise EditError('cannot create parameter Comments: the file has %d distinct string-set tags (need exactly 1); nothing was changed' % len(c))
    body = struct.pack('<I', 1) + struct.pack('<q', _CREATE_BIP[o['param']]) + struct.pack('<I', len(o['value'])) + o['value'].encode('utf-16le')
    ed._rec_edit(o['eid'], [(ptr[0][2], 4, b'\xff\xff\xff\xff' + struct.pack('<H', next(iter(c)))), (max(l[3] for l in before), 0, body)])


def _text_match_route(ed, o):
    """c3x-opusjudge 297: a set_string addressed by OLD TEXT only (no param/pid) skipped every name-keyed guard (STRING_CLASS_UNEXPOSED, formula/nested family checks,
    read-only values): Autodesk 2026 template curtain panel type 5290 'Construction Type Id' (read-only in Revit's API) was accepted by text. GUARD ONLY: the entry the
    text path writes (rvtedit _str_edit: the FIRST ParamValueAString.m_value whose trace text equals match) is mapped to the parameter id whose entry is byte-contiguous
    with it, and that parameter's guards run (_string_guards, with the reader's name). The write itself stays on the old path, so accepted outputs are byte-identical.
    Always returns False (the caller then writes)."""
    if o.get('match') is None: return False
    log = ed.g.e.trace(o['eid'])[3]
    ent = next((l for l in log if l[1] == 'ParamValueAString.m_value' and l[4] == o['match']), None)
    if ent is None: return False
    idn = next((l for l in log if l[1] == 'ParamValueAString.m_paramId' and (l[3] == ent[2] or l[2] == ent[3]) and _value_entry(log, 'AString', l) is ent), None)
    p = _eid_val(idn[4]) if idn is not None else None
    if p is None: return False      # not a parameter value (no id entry owns it): nothing name-keyed to check
    o2 = _canon_builtin_name({'op': 'set_string', 'eid': o['eid'], 'pid': p, 'value': o['value']})
    _string_guards(ed, o2, p)
    return False


def _string_guards(ed, o, pid):
    """name/id guards of a string parameter edit (shared by the by-parameter path and the text path, c3x-opusjudge 297)"""
    if isinstance(pid, int) and pid > 0:      # c4x-opusyears 180: family text parameter: formula-driven / reporting / nested-associated ones are refused like set_num
        rr = os.path.expanduser('~/rvt-research')
        if rr not in sys.path: sys.path.insert(0, rr)
        import rvt_xcache
        try: _recs = rvt_xcache.get_x_ro(ed.src)['recs']
        except Exception as x: raise EditError('could not read the family parameter definitions (%s) to check parameter %d for a formula: refused, nothing was changed' % (type(x).__name__, pid))
        _refuse_formula_param(_recs, pid, o.get('param'))
        if os.environ.get('RVTBALLET_SETNUM_NESTED') != '1': _refuse_nested_family_param(_recs, o['eid'], pid)
    if o.get('param') in STRING_READONLY: raise EditError('parameter %r on element %d is read-only in Revit (derived from the analytic construction chosen from Revit\'s library; Revit\'s own API refuses to set it), so a bare write would make it disagree with that choice; nothing was changed. Choose the construction in Revit.' % (o.get('param'), o['eid']))      # c3x-opusjudge 297
    _scls = ed.g.e.trace(o['eid'])[2].get('class') or ''; _scu = STRING_CLASS_UNEXPOSED.get(_scls, ())
    if _scu is None or o.get('param') in _scu or o.get('param') in STRING_NAME_DERIVED: raise EditError('parameter %r is stored on element %d (%s) but Revit does not show this stored text (it is hidden on that kind of element or derived, measured in Revit 2026): the edit would be accepted yet have no effect; nothing was changed' % (o.get('param') or pid, o['eid'], _scls))


def _set_string_by_pid(ed, o):
    """overwrite the string value that belongs to ONE parameter id (exact log entry), not 'the first value with this text'"""
    import struct
    try: pid = _resolve_pid(ed, o)
    except EditError:
        if os.environ.get('RVTBALLET_CREATE_ASTRING') == '1' and o.get('pid') is None and o.get('param') in _CREATE_BIP and not o.get('expect'): _create_astring(ed, o); return      # opt-in, default stays a refusal
        raise
    _string_guards(ed, o, pid)
    log = ed.g.e.trace(o['eid'])[3]
    for k, l in enumerate(log):
        if l[1] == 'ParamValueAString.m_paramId' and _eid_val(l[4]) == pid:
            # the value entry is the one whose bytes are CONTIGUOUS with this id entry (directly after, else directly before): never 'the nearest value' (that picked the neighbouring parameter)
            vn = _value_entry(log, 'AString', l)
            if vn is None: break
            if o.get('expect') is not None and _full_astr(ed, vn) != str(o['expect']): raise EditError('element %d parameter is %r, not the expected %r: nothing was changed' % (o['eid'], vn[4], o['expect']))      # stale expected value (c3x-rvttype)
            if _full_astr(ed, vn) == str(o['value']): raise EditError('element %d: parameter already has the value %r; nothing to change, nothing was written' % (o['eid'], o['value']))      # c4x-rvtdiff 199: was a bare gate refusal (not_applied)
            nb = struct.pack('<I', len(o['value'].encode('utf-16le')) // 2) + o['value'].encode('utf-16le'); ed._rec_edit(o['eid'], [(vn[2], vn[3] - vn[2], nb)]); return
    raise KeyError('string parameter %d not stored on %d' % (pid, o['eid']))


UNIQUE_CLASS = __import__('re').compile(r'(Tracker|Tracking(Elem|Element)?|Settings?(Elem|Element)?|Table|Manager|Navigator|Library|Cache|Lock)$|^AllProject|^ProjectInfo|^Units')      # singleton-style classes; evidence: AllProjectRevisions delete -> Revit repair dialog (c7x-rvtmatrix, 2024 VM)


WALLROT = [False]      # set by _rvtedit_pass when an isolated SWall was rotated (c1x-rvtmove 2026-11-15)
MOVE_VM_VERIFIED = {'FamilyInstance', 'ImportInstance', 'TextNote', 'Level', 'Grid', 'RvtLinkInstance'}      # classes whose move was opened in the Revit VM with a matching API readback (ledger rung 1); ImportInstance incl. a PINNED link (Pinned is not stored in the record: 3rd Revit 2024 open clean, bbox +1 X, pinned kept); anything else with an origin field (groups, stairs, imports, masses ...) would move without its dependents: refused 
# c4x-opusyears 112: before adding Stairs/StairsElement here, the host guard (_hosted_on: m_hostId / m_embeddedTo) must also read BaseRailing.m_stairsId and
# StairsPathElement.m_linkInstOrHostId (railings and stair paths name their stair there; Arch_Link 2021: 13 railings), or a stair move leaves them behind.
BUILTIN_TYPE_CLASSES = {'CompoundCeilingType', 'DimensionStyle', 'CategoryElem', 'BrowserOrganization', 'ColorFillSchema'}      # c7x-opusmoves j86 (SEVERITY 1): Revit 2024 refuses its own delete of CompoundCeilingType 567 'Generic' (Construction template) while user types 7024/7029/7030 delete fine; header flags and references are identical, the only difference is the built-in low id, so type-like classes with a document-built-in id are refused
BUILTIN_TYPE_ID_MAX = 1000      # every accepted type/style delete with a Revit verdict has id >= 7024 (DimensionStyle 99725/140502/140558/257730, ceiling 7024-7030, BrowserOrganization 12976, ColorFillSchema 73963)
REVIT_REFUSES_DELETE = {'BasePoint', 'AutoJoinTracker', 'AssemblyCodeTable'}      # c7x-opusmoves j79 (+ j80: AssemblyCodeTable 505525 Snowdon Structural 2024, same ArgumentException): Revit 2024's own Document.Delete throws ArgumentException ('One or more of the elementIds cannot be deleted') for BasePoint 80928/80931 and AutoJoinTracker 75944 (Construction template); a file without them is not one Revit can make, so they are never deleted (no override)
DELETE_VM_VERIFIED = {'Ceiling', 'CategoryElem', 'BrowserOrganization', 'SWall', 'ColorFillSchema', 'Floor', 'CompoundCeilingType', 'DBViewPlan', 'Viewport', 'DimensionStyle', 'RoomElem', 'FamilyInstance', 'TextNote', 'IndependentTag', 'RoomTag', 'ScheduleInstance', 'DBViewSchedule', 'ProfileRoof', 'DBDrawing', 'LinearDimString', 'RadialDim', 'AngularDim'}      # Revit 2024 VM, single-element delete on the cols2 scene: opens with no repair prompt (SWall: only Revit's own 'Room is not in a properly enclosed region' warning, the true consequence of removing a bounding wall) (c7x-rvtmatrix); RoomElem clean in VM too; FamilyInstance/TextNote/IndependentTag/RoomTag/ScheduleInstance/DBViewSchedule opened clean in the Revit 2024 VM on Snowdon HVAC and Structural (c1x-rvtdel, class-count dumps exact, FamilyInstance cascade took its tags); DBDrawing (sheet, only when _is_sheet; Revit 2024 VM c3x-rvtdel 134: Structural S000 921485 delete, 24 ids = Revit's own, clean open cmp 0/0, element missing, walls 58/56 as baseline; n=1) was REMOVED earlier: delete leaves the sheet's Viewport with m_dbDrawingId pointing at the deleted sheet (dangling; Revit cascades the viewport), the VM open compare did not see it; extend only with a VM verdict


CURTAIN_PART_CATS = {-2000171: 'curtain wall mullion', -2000170: 'curtain wall panel', -2000127: 'railing baluster', -2008165: 'division profile'}      # parts owned by a host system (curtain grid / railing): move and delete refused (see _delete). Balusters c5x-opusyears: 2021 Arch_Link delete saved by the research path, Snowdon Site 2024 delete accepted by the DEFAULT path, no Revit evidence


def _fi_category(ed, eid):
    """signed category id of an element (template header; 2026 files: the reader's header table), or None. 4-byte (2020-2023) and 8-byte ids both come back signed"""
    def _s(v):
        v = int(v); return v - (1 << 64) if v >= (1 << 63) else (v - (1 << 32) if (1 << 31) <= v < (1 << 32) else v)
    try:
        c = ed._category(ed.g.template(eid))
        if c is not None: return _s(c)
    except Exception: pass
    try:
        import rvt_xcache, re as _re
        m = _re.search(r'(-?\d+)', str(rvt_xcache.get_x_ro(ed.src)['eh'][eid]['m_categroryId']))
        if m: return _s(m.group(1))
    except Exception: pass
    return None


IN_USE_GUARD_CLASSES = {'DimensionStyle', 'CompoundCeilingType', 'AssemblyCodeTable', 'BrowserOrganization', 'ColorFillSchema'}      # type-like classes whose users are not in the header deletion lists
IN_USE_GUARD_ALLOW = 5      # (+2 per own preview LegendComponent, _type_previews: m_componentType in its record + its id; c7tw24_7030 7 = 5 + 2) measured: an id occurs 5 times more in the file before delete than after (own record + lists), Structural 2024 DimensionStyle/CategoryElem/CompoundCeilingType


def tags_hosting(ed, eid):
    """ids of IndependentTag elements whose host reference (RoomBoundingItem.m_linkInstOrHostId) is eid (the tag is not in the host's deletion list). Reads the decoded records of the reader cache (rvt_xcache), no per-element trace."""
    import rvt_xcache
    needle = 'EID(%d)' % int(eid); out = []
    for key, rec in rvt_xcache.get_x(ed.src)['recs'].items():
        if key[1] == 'IndependentTag' and needle in str(rec.get('fields')): out.append(int(key[0]))
    return sorted(out)

def _noid(x):
    """element id slot holding 'no element' (-1): 8-byte form (2024+) >= 2**62, 4-byte form (Revit 2020-2023) 0xFFFFFFFF (2**31..2**32-1 never holds a real id)"""
    return x >= 2 ** 62 or 2 ** 31 <= x < 2 ** 32

def _delete(ed, eid):
    """delete with what Revit's Delete removes: class-specific paths of rvtedit (floor / view / sheet), else owned_set; returns every deleted id (they all go in the manifest)"""
    try: cls = ed.g.e.trace(eid)[2]['class']
    except (IndexError, KeyError, StopIteration): raise EditError('element %d does not exist in this file (no record with that id); nothing was changed' % eid)
    if _is_pinned(ed, eid): raise EditError('element %d is pinned (Element.m_locked): deleting a pinned element is refused, as the Revit UI does ("Pinned elements cannot be deleted"); unpin it first; nothing was changed' % eid)      # c7x-opusmoves item 57: _delete had no pinned check (moves/rotates did)
    if cls in ('Viewport', 'CategoryElem', 'ScheduleInstance'):      # item 162 added ScheduleInstance (Structural 2024 1027944 delete left DBViewSchedule 1027940 naming it); c1x-rvtdel item 158 (ESCAPE, raw EID scan tools/rvt_dangling_raw.py, Construction 2024): CategoryElem 142100 delete left DBViewSchedule 5499 and GStyleElem 142101 naming it; Viewport 268 delete left DBDrawing 269 naming it. Refuse while any other record still mentions the id
        import rvt_xcache as _xc2
        _nd = 'EID(%d)' % int(eid); _nb = [int(k2[0]) for k2, r2 in _xc2.get_x(ed.src)['recs'].items() if int(k2[0]) != int(eid) and _nd in str(r2.get('fields')) and int(k2[0]) not in getattr(ed, '_deleted_ids', ())]
        if _nb: raise EditError('element %d is a %s still named by %s (%d record(s)): Revit rewrites or removes those with it and this editor does not reproduce that; nothing was changed' % (eid, cls, _nb[:5], len(_nb)))
    if cls == 'Viewport':      # c6x-opusyears: Revit takes the viewport's view off the sheet; the view record is not rewritten here, so refuse when it still names this viewport (a reset is witnessed only for sheet deletes)
        _v = _field64(ed, eid, 'Viewport.m_dbViewId')
        if _v is not None and not _noid(_v):
            try: _sv = _field64(ed, _v, 'DBView.m_sheetViewportElemId')
            except (IndexError, KeyError, StopIteration): _sv = None
            if _sv == eid: raise EditError('viewport %d: its view %d still names it in DBView.m_sheetViewportElemId; deleting only the viewport would leave that reference dangling (not reproduced for a single viewport delete); nothing was changed' % (eid, _v))
            VP_UNPLACED.append(_v)
    if cls.startswith('DBView') and cls != 'DBViewType' and _is_sheet(ed, eid): cls = 'DBDrawing'      # c3x-rvtdel 134: a sheet (named by the Viewport.m_ownerDBViewId of its views) is gated as a sheet, not as the drafting view class it reads as
    if cls == 'Level' and os.environ.get('RVTBALLET_DELETE_LEVEL_CASCADE') == '1': _r = _delete_level(ed, eid); _path_net(ed, eid, _r); return _r      # c2x-opusmoves q118 net; c1x-opusmoves: Revit twin opm_lvldel26 cascade + survivor rules (opt-in until VM-judged)
    if cls in BUILTIN_TYPE_CLASSES and 0 < int(eid) < BUILTIN_TYPE_ID_MAX: raise EditError('element %d is a built-in %s (created with the document, id < %d): Revit itself refuses to delete it (Document.Delete: "ElementId cannot be deleted", CompoundCeilingType 567 Generic, j86); not deleted, nothing was changed' % (eid, cls, BUILTIN_TYPE_ID_MAX))
    if cls in REVIT_REFUSES_DELETE: raise EditError('element %d is a %s: Revit itself refuses to delete this element (Document.Delete: "One or more of the elementIds cannot be deleted"); not deleted, nothing was changed' % (eid, cls))
    if os.environ.get('RVTBALLET_DELETE_ANY') != '1' and cls not in DELETE_VM_VERIFIED:
        raise EditError('element %d is a %s: delete is only enabled for classes whose output was opened in Revit without a repair prompt (%s); other classes are refused (override for experiments: RVTBALLET_DELETE_ANY=1)' % (eid, cls, ', '.join(sorted(DELETE_VM_VERIFIED))))
    if os.environ.get('RVTBALLET_DELETE_ANY') != '1':      # year gate: the whitelist is 2024-verified; 2026 verified only for SWall/FamilyInstance/Floor (Revit 2026 VM open clean) and IndependentTag (VM open clean + API readback: 1 id gone, 0 others changed; c3x-rvtdel); other years never gated
        import re as _re, cfb as _cfb
        try: fy = int(_re.search(r'(20[12]\d)', bytes(_cfb.CFB(open(ed.src, 'rb').read()).streams()['BasicFileInfo'].data).decode('utf-16le', 'ignore')).group(1))
        except Exception: raise EditError('delete refused: cannot read the Revit version of the file')
        if fy != 2024 and os.environ.get('RVTBALLET_DELETE_YEAR_ANY') != '1' and not (fy == 2026 and cls in ('SWall', 'FamilyInstance', 'Floor', 'IndependentTag', 'RoomTag', 'TextNote', 'ProfileRoof', 'Ceiling')) and not (fy == 2025 and cls in ('SWall', 'FamilyInstance', 'IndependentTag', 'RoomTag', 'TextNote', 'AngularDim', 'Floor', 'ProfileRoof', 'Ceiling')): raise EditError('delete of a %s is not VM-verified on Revit %d files (verified: 2024; 2025 only SWall/FamilyInstance/IndependentTag/RoomTag/TextNote/AngularDim/Floor/ProfileRoof/Ceiling (Floor + ProfileRoof: Revit-made elements on Construction + Precast CHS/CSY templates, strict judge PASS, c2x-opusmoves q119-q134; HVAC 2025 RoomTag and TextNote, Structural 2025 AngularDim strict judge PASS; 6 column tags, Structural 2025 judge PASS), ledger PASS rows Snowdon Structural column/beam/wall and Facades window, Revit 2025 VM open clean + readback; 2026 only SWall/FamilyInstance/Floor/IndependentTag/RoomTag/TextNote/ProfileRoof/Ceiling (HVAC 2026 RoomTag and TextNote strict judge PASS; ProfileRoof: 6 Revit-made roofs on 3 templates, glazing + basic, strict judge PASS, Revit delete set == ours, c2x-opusmoves q119-q130)): refused, nothing changed' % (cls, fy))
    _delete_roombounding_refuse(ed, eid, cls)
    if cls not in DELETE_VM_VERIFIED and UNIQUE_CLASS.search(cls): raise EditError('element %d is a %s: a project-wide settings / tracker / table element that Revit expects to exist exactly once (deleting AllProjectRevisions made Revit show "Repair Missing Unique Elements"); not deleted' % (eid, cls))
    if cls == 'RoomElem' and os.environ.get('RVTBALLET_DELETE_ROOM_CASCADE') == '1': _r = _delete_room(ed, eid); _path_net(ed, eid, _r); return _r      # c2x-opusmoves q118 net; c3x-opusmoves: Revit's witnessed cascade (opt-in until the Revit VM verdict)
    if cls == 'RoomElem' and os.environ.get('RVTBALLET_DELETE_ROOM_TAGGED') != '1':
        # c1x-rvtdel item 114: after a room delete the room's RoomTag(s) and the LevelRoomPlan still hold its id (dangling, measured Structural 2024 room 583143: RoomTag 583144, LevelRoomPlan 582607); Revit's own cascade for tags is not verified, so tagged rooms are refused
        import rvt_xcache, re as _re
        needle = 'EID(%d)' % int(eid); tg = [int(k2[0]) for k2, r2 in rvt_xcache.get_x(ed.src)['recs'].items() if k2[1] == 'RoomTag' and needle in str(r2.get('fields'))]
        if tg: raise EditError('room %d is tagged by RoomTag %s: a room delete would leave those tags pointing at a missing room (Revit cascade not reproduced); nothing was changed' % (eid, tg[:5]))
    if cls == 'SWall' and os.environ.get('RVTBALLET_DELETE_WALL_JOINED') != '1':
        # c1x-rvtdel item 119: paired Revit Delete(1139388) on Structural/Site 2024 rewrote the joined neighbour wall (EndInfo/CDJoinInfo join entry cleared, face history regenerated); our delete left that join entry naming the removed wall. Walls still named by another SWall (joins) are refused until the neighbour patch is reproduced.
        import rvt_xcache
        needle = 'EID(%d)' % int(eid); nb = [int(k2[0]) for k2, r2 in rvt_xcache.get_x(ed.src)['recs'].items() if k2[1] in ('SWall', 'Floor', 'VarSketch', 'CurveElem', 'BaseRailing', 'LinearDimString', 'SketchPlane') and int(k2[0]) != int(eid) and needle in str(r2.get('fields')) and int(k2[0]) not in getattr(ed, '_deleted_ids', ())]
        # c6x-rvtwrite 136c (ESCAPE): Snowdon Electrical 2024 SWall 1592530 delete was accepted as [1592530] alone while SketchPlanes 1592563 and 1626787 still named it (raw-dangling 2): SketchPlane added
        if nb: raise EditError('wall %d is still named by element(s) %s whose join data or sketch/boundary geometry still names it: Revit rewrites those elements on delete (join entry cleared, geometry regenerated) and this editor cannot reproduce that; nothing was changed' % (eid, nb[:5]))
    if cls == 'SWall' and os.environ.get('RVTBALLET_DELETE_WALL_JOINED') != '1':      # opusmoves 2026-11-22 (edit layer; the save gate's survivor-drift check also refuses it: Host Id -> -1): Facades 2024 wall 802674 hosts windows 802675.. via InsertableInst.m_hostId; the delete removed the wall alone ([802674]) and left the hosted instances naming a deleted host (Revit deletes hosted instances with their wall)
        hw = [h for h in _hosted_on(ed, eid) if h not in getattr(ed, '_deleted_ids', ())]
        if hw: raise EditError('wall %d hosts %d element(s) (%s): Revit deletes hosted doors/windows with their wall and this editor does not reproduce that cascade; delete the hosted elements first. Nothing was changed' % (eid, len(hw), ', '.join(map(str, hw[:5]))))
    if cls == 'FamilyInstance':
        # c4x-rvtmatrix item 53 (ESCAPE): deleting a Title Blocks instance owned by a drafting view (Element.m_ownerDBViewId = DBViewDrafting) on the 2026 HVAC sample was accepted (gate 0 diffs, our reader saw 1 element gone) but Revit's API readback of the output showed 9 fewer elements (title block, ViewSchedule, ScheduleSheetInstance, GraphicsStyle, 5 uncategorised). View-owned instances (title blocks, detail components, annotation symbols) are refused until their delete is reproduced exactly; model instances (no owner view; Structural 2024 588559 measured exactly -1 in Revit) stay allowed.
        import re as _re
        for l in ed.g.e.trace(eid)[3]:
            if l[1] == 'Element.m_ownerDBViewId':
                m = _re.search(r'(\d+)', str(l[4])); ov = int(m.group(1)) if m else None
                if ov is not None and not _noid(ov):      # 2020-2023 store 4-byte ids: -1 (no owner view) reads as 4294967295 and was taken for an owner, refusing every model instance (c3x-opusyears)
                    try: oc = ed.g.e.trace(ov)[2]['class']
                    except Exception: oc = '?'
                    raise EditError('element %d belongs to a view (owner %s %d: a title block, detail component or annotation symbol): deleting it makes Revit also drop dependent elements (a schedule and related records were lost in the Revit readback of a measured 2026 delete) that this editor cannot reproduce; nothing was changed' % (eid, oc, ov))
                break
    if cls == 'FamilyInstance' and os.environ.get('RVTBALLET_DELETE_HOSTED') != '1' and not any(l[1] == 'FamilyInstance.m_superInstanceId' and 0 < (int(__import__('re').findall(r'\d+', str(l[4]))[0]) if __import__('re').findall(r'\d+', str(l[4])) else 0) and not _noid(int(__import__('re').findall(r'\d+', str(l[4]))[0])) for l in ed.g.e.trace(eid)[3]):      # nested children are refused by the membership check below with its own message
        # c4x-rvtdiff 151 (ESCAPE): deleting a window hosted in a wall was accepted (gate 0 diffs, Facades 2024 593207) but Revit-made delete (witness c4x_wdel1) also regenerates the host walls (cutout list, face/edge history, record lengths -1.2/-2.4 KB) and a dimension; the writer leaves the walls stale
        import re as _re
        for l in ed.g.e.trace(eid)[3]:
            if l[1] in ('InsertableInst.m_hostId', 'InsertableInst.m_extraHostIds'):
                _t = ed.g.e.trace(eid); _ids = ed._idl(ed.g.e.m.parts[_t[0]]['joined'], l[2], l[3], l[4]) if l[1] == 'InsertableInst.m_extraHostIds' else [int(x) for x in _re.findall(r'\d+', str(l[4]))]      # list from its bytes (logged value cut at 60 chars)
                for hid in _ids:
                    if 0 < hid and not _noid(hid):
                        try: hc = ed.g.e.trace(hid)[2]['class']
                        except Exception: hc = '?'
                        try: _cat = ed._category(ed.g.template(eid))
                        except Exception: _cat = None
                        if _cat is None:      # 2026 files: g.template has no header for the id (IndexError); the reader's header table carries the category (ElementHeader.m_categroryId)
                            try:
                                import rvt_xcache, re as _re2
                                _m = _re2.search(r'(\d+)', str(rvt_xcache.get_x_ro(ed.src)['eh'][eid]['m_categroryId']))
                                if _m: _cat = int(_m.group(1)) - (1 << 64) if int(_m.group(1)) >= (1 << 63) else int(_m.group(1))
                            except Exception: _cat = None
                        if hc == 'SWall' and _cat in (-2000014, -2000023): continue      # c4x-rvtdiff 153: Windows/Doors in a straight wall: Revit regenerates the wall on open and its API Area/Volume of both host walls of Facades 2024 593207 equal the Revit-made delete (VM probes wp2_*), 2025/2026 ledger PASS rows
                        if hc == 'SketchPlane' and os.environ.get('RVTBALLET_DELETE_SKETCHPLANE_HOSTED') == '1': continue      # c4x-opusyears 64 (RESEARCH opt-in until a VM twin shows what Revit does with the work plane): a work-plane-based instance names its SketchPlane as host; a plane has no cutouts or face history, so the regenerated-host reason may not apply
                        if hc != 'Level': raise EditError('element %d is hosted in a %s (%d): Revit regenerates the host geometry when a hosted instance is deleted (wall cutout and face history records are rewritten) and this editor cannot reproduce that; nothing was changed' % (eid, hc, hid))
    if cls == 'FamilyInstance' and os.environ.get('RVTBALLET_DELETE_CURTAIN') != '1' and _fi_category(ed, eid) in CURTAIN_PART_CATS:
        # c5x-opusyears: a curtain mullion / panel belongs to its wall's curtain grid. Autodesk Arch_Link_Model 2021 mullion 235199: Revit's own API Delete refuses it
        # ('ElementId cannot be deleted'); our delete opened clean but Revit regrew 2 panels and 2 mullions (Width/Length/Area changed), a model Revit cannot produce
        raise EditError('element %d is a %s: it belongs to its host system (curtain grid or railing; Revit refuses to delete it alone, or rebuilds the host around the gap) and this editor cannot reproduce that; nothing was changed' % (eid, CURTAIN_PART_CATS[_fi_category(ed, eid)]))
    if cls not in ('IndependentTag', 'ViewSheet') and not cls.startswith('DBView'):
        # c4x-rvtmatrix item 81: a tag points at its host through RoomBoundingItem.m_linkInstOrHostId and is NOT in the host's deletion list, so owned_set/cascade never saw it. 2025 Structural column delete (606331) was accepted (gate 0 diffs) and left Tag 869338 dangling; Revit dropped the tag on open (readback 2 elements gone, not 1). Refuse while a tag still names the element.
        tg = [t for t in tags_hosting(ed, eid) if t not in getattr(ed, '_deleted_ids', ())]      # a tag deleted earlier in the same batch is not dangling
        if tg: raise EditError('element %d is the host of %d tag(s) (%s): deleting it would leave dangling tag references (Revit removes the tags itself on open, so the saved file would differ from what was requested); delete the tags first. Nothing was changed' % (eid, len(tg), ', '.join(map(str, tg[:5]))))
    if cls == 'DimensionStyle' and ed.g.W == 8: _r = _delete_dimstyle(ed, eid); _path_net(ed, eid, _r); return _r      # c2x-opusmoves q118 net      # c7x-opusmoves queue 39: Revit's witnessed cascade (font + 3 categories + their GStyles, Family m_familyIds drop); refuses any other form
    if cls in IN_USE_GUARD_CLASSES:
        # a type/style that other elements still reference: Structural 2024 DimensionStyle 908160 is used by 12 dimensions, the old delete removed only its own record (1 id) and left 12 dangling type refs (escape). Revit refuses or cascades; we refuse.
        import re as _re
        w = ed.g.W; pat = _re.escape(int(eid).to_bytes(w, 'little')); n = sum(len(_re.findall(pat, p['joined'])) for p in ed.g.e.m.parts.values())
        if n > IN_USE_GUARD_ALLOW + 2 * len(_type_previews(ed, [eid])): raise EditError('element %d is a %s still referenced by other elements (%d occurrences of its id in the element streams, own record and id lists account for at most %d): deleting it would leave dangling references; nothing was changed' % (eid, cls, n, IN_USE_GUARD_ALLOW))
    if cls == 'FamilyInstance':
        # c6x-rvtwrite item 160: a window/door with nested sub-instances (FamilyInstance.m_superInstanceId = eid, Facades 2026 593281 -> 593282) loses them in Revit; delete does not cascade them, so the save was only refused after a 30 min write+verify (422 'changed parameters of survivors'). Refuse up front, nothing changed.
        import rvt_xcache
        needle = 'EID(%d)' % int(eid); kids = [int(k2[0]) for k2, r2 in rvt_xcache.get_x(ed.src)['recs'].items() if k2[1] == 'FamilyInstance' and int(k2[0]) != int(eid) and ("'m_superInstanceId': " + needle) in str(r2.get('fields')) and int(k2[0]) not in getattr(ed, '_deleted_ids', ())]
        if kids: raise EditError('element %d has %d nested sub-instance(s) (%s): Revit deletes them with it and this editor does not cascade them; nothing was changed' % (eid, len(kids), kids[:5]))
        wn = [int(k2[0]) for k2, r2 in rvt_xcache.get_x(ed.src)['recs'].items() if k2[1] == 'SWall' and needle in str(r2.get('fields')) and int(k2[0]) not in getattr(ed, '_deleted_ids', ())]      # c6x-rvtwrite item 166 (ESCAPE): Facades 2024 FamilyInstance 593207 was accepted as 1 id while SWalls 593193/593206 still name it (m_instId, curtain infill): dangling
        if wn: raise EditError('element %d is still named by wall(s) %s (infill/inserts): Revit rewrites such walls and this editor cannot reproduce that; nothing was changed' % (eid, wn[:5]))
    if cls == 'Floor' and os.environ.get('RVTBALLET_DELETE_FLOOR_WALLREF') != '1':
        # c1x-rvtdel item 120: Site 2024 floor 1139521 is still named by walls 1139388/1139389 (field scan); a Revit-made wall delete rewrote exactly such a neighbour (join data, regenerated geometry), so a floor named by a wall is refused until a paired Revit floor delete shows the neighbour patch
        import rvt_xcache
        needle = 'EID(%d)' % int(eid); nb = [int(k2[0]) for k2, r2 in rvt_xcache.get_x(ed.src)['recs'].items() if k2[1] == 'SWall' and needle in str(r2.get('fields')) and int(k2[0]) not in getattr(ed, '_deleted_ids', ())]
        if nb: raise EditError('floor %d is still named by wall(s) %s: Revit rewrites such walls when the floor goes and this editor cannot reproduce that; nothing was changed' % (eid, nb[:5]))
    if cls == 'Floor' or (cls == 'Ceiling' and os.environ.get('RVTBALLET_DELETE_CEILING', '1') == '1'):      # c2x-opusmoves q137/q138/q141: a Ceiling owns its VarSketch through ExtrusionHelper like a Floor; default on after Revit twin set equality + judge1 strict PASS on 3 template files per year 2024-2026; '0' = old generic path (refused by the survivor net)
        # delete_floor looks up the class of every candidate id with a full record decode (about 60 s each on a big file, the same ids many times: 1590 s of a 1676 s two-delete save, profiled); cache those read-only lookups until the first real deletion
        tr0 = ed.g.e.trace; memo = {}
        def tr(x, *a, **k):
            if a or k: return tr0(x, *a, **k)
            if x not in memo: memo[x] = tr0(x)
            return memo[x]
        d0 = ed.delete
        def dele(*ids):
            _cl = lambda x: tr(x)[2]['class']      # c6x-rvtwrite 136c (ESCAPE): Snowdon Electrical 2024 Floor 1484949: delete_floor's dependents included DBViewPlan 1391061 (8 ids) while Viewer, SunAndShadowSettings, Viewport and SketchGrid still named it (34 raw-dangling). Revit's own cascade for a view that depends on a floor is unverified: refuse
            _v = [i for i in ids if int(i) != int(eid) and (_cl(i).startswith('DBView') or _cl(i) in ('Viewport', 'Viewer'))]
            if _v: raise EditError('floor %d: its delete set contains view(s) %s that other elements (viewport, viewer, sun settings) still name; deleting them would leave dangling references; nothing was changed' % (eid, _v[:5]))
            ed.g.e.trace = tr0; ed.delete = d0
            _f = sorted(_orphan_followers(ed, ids) - {int(i) for i in ids}); _extra.extend(_f)      # radial dims / warnings whose refs all go (twin opm_fldelw25_935216)
            return d0(*(list(ids) + _f))      # no cache once records change
        _extra = []
        ed.g.e.trace = tr; ed.delete = dele
        try: _r = list(ed.delete_floor(eid))
        finally: ed.g.e.trace = tr0; ed.delete = d0
        _r = sorted(set(_r) | set(_extra)); _path_net(ed, eid, _r); return _r      # c2x-opusmoves q115: the floor path skipped the net
    if cls.startswith('DBView') and cls not in ('DBViewType',) and _is_sheet(ed, eid): cls = 'DBDrawing'      # c1x-rvtdel 132: a sheet can read as DBViewDrafting; it is a sheet when some Viewport names it in m_dbDrawingId or m_ownerDBViewId
    if cls.startswith('DBView') and cls not in ('DBViewType',):
        if any(l[1] == 'DBView.m_isTemplate' and str(l[4]).strip() in ('1', 'True') for l in ed.g.e.trace(eid)[3]):      # Structural 2024 template 780021 was deleted (2 ids) while dozens of views carry DBView.m_viewTemplateId = 780021: dangling template refs (escape)
            raise EditError('element %d is a view template: views may still use it (DBView.m_viewTemplateId) and deleting it would leave dangling references; nothing was changed' % eid)
        try: _sv = _field64(ed, eid, 'DBView.m_sheetViewportElemId')      # c1x-rvtdel item 154 (ESCAPE): Structural 2024 view 843511 placed on sheet S100 was accepted; delete_view only handles views that are not on a sheet, so its Viewport (m_dbViewId) would dangle
        except (IndexError, KeyError, StopIteration): _sv = None
        if _sv is not None and not _noid(_sv):
            raise EditError('element %d is a view placed on a sheet (viewport %d): Revit removes the viewport with it and this editor does not reproduce that; nothing was changed' % (eid, _sv))
        _dv = list(ed.delete_view(eid)); _dangling_net(ed, eid, _dv); return _dv
    if cls == 'ViewSheet':
        _r = list(ed.delete_sheet(eid) or [eid]); _path_net(ed, eid, _r); return _r      # c2x-opusmoves q115
    if cls == 'ProfileRoof':      # c1x-rvtdel item 127: the generic path kept the roof's VarSketch as an orphan; the floor cascade (sketch + curves + plane named in the deletion list) removes it
        import re as _re
        g = ed.g; cl = lambda x: g.e.trace(x)[2]['class']; out = {int(eid)}
        _T = g.template(eid)
        for n, o, en, v in _T['hlog']:
            if n == 'ElementParents.m_appearanceParents':      # ids from the list bytes (the logged value v is cut at 60 chars)
                out |= {int(x) for x in ed._idl(_T['hdr'], o, en, v) if int(eid) - 3 <= int(x) < int(eid) and cl(int(x)) == 'VarSketch'}
        todo = [x for x in out if x != int(eid)]
        while todo:
            n = todo.pop()
            for y in ed.dependents(n):
                if y not in out and cl(y) in ('VarSketch', 'CurveElem', 'SketchPlane'): out.add(y); todo.append(y)
        if os.environ.get('RVTBALLET_ROOF_DEL_FOLLOWERS', '1') == '1':      # c2x-opusmoves q117: Revit twin c2rfdel24 (Construction 2024 + roof 301556) removed our 7 ids + the 10 sketch
            import re as _re4, rvt_xcache as _xc4      # LinearDimStrings (m_groupId = the roof's VarSketch) + Curtain Panels FI 301572 (m_hostId = the roof), changed 0 survivors
            sk = {x for x in out if cl(x) == 'VarSketch'}; _fl = set()
            for k4, r4 in _xc4.get_x(ed.src)['recs'].items():
                i4, f4 = int(k4[0]), str(r4.get('fields'))
                if i4 in out: continue
                if k4[1] == 'LinearDimString' and {int(x) for x in _re4.findall(r"'m_groupId': EID\((\d+)\)", f4)} & sk: _fl.add(i4)
                elif k4[1] == 'FamilyInstance' and {int(x) for x in _re4.findall(r"'m_hostId': EID\((\d+)\)", f4)} == {int(eid)}: _fl.add(i4)
            out |= _fl
        ids = sorted(out); ed.delete(*ids); _path_net(ed, eid, ids); return ids      # c2x-opusmoves q115
    if cls == 'DBDrawing':      # c1x-rvtdel items 122/130/131: Revit-made Delete of a sheet removes the cascade WITHOUT InitialViewSettings and the sheets tracker, un-places the views of its viewports (DBView.m_sheetViewportElemId -> -1) and nulls InitialViewSettings.m_initialViewId when it named the sheet
        import re as _re, struct as _st
        cl = lambda x: ed.g.e.trace(x)[2]['class']
        allids = list(ed.cascade(eid)); ids = sorted(i for i in allids if cl(i) not in ('InitialViewSettings', 'ScheduleInstanceBaseOnSheetsTracker'))
        def _own(x):
            for l in ed.g.e.trace(x)[3]:
                if l[1] == 'Element.m_ownerDBViewId':
                    m = _re.search(r'(\d+)', str(l[4])); return int(m.group(1)) if m else None
        # c2x-rvtwrite item 44: HVAC 2024 sheet 1363532, Revit's own Delete = 18 ids = the sheet + elements OWNED by it + its 3 neighbours (Viewer, Viewport, DBDrawing at id+1..+3); the generic cascade took 49 (annotations and groups owned by OTHER views). Keep only that set.
        ids = [i for i in ids if i == int(eid) or _own(i) == int(eid) or (int(eid) < i <= int(eid) + 8 and cl(i) in ('Viewer', 'Viewport', 'DBDrawing'))]
        for i in list(ids):      # a schedule placed on the sheet is owned by it (HVAC 1542773 is Viewport 1542775's m_dbViewId, a dependency not a dependent, so the cascade misses it); Revit deletes it with the sheet
            if cl(i) == 'Viewport':
                m = [l for l in ed.g.e.trace(i)[3] if l[1] == 'Viewport.m_dbViewId']; v = int(_re.search(r'\d+', str(m[0][4])).group(0))
                if v not in ids and v < 2**40 and _own(v) == int(eid): ids.append(v)
        ids = sorted(ids)
        import rvt_xcache as _xc      # c1x-rvtdel item 157 (ESCAPE): Construction 2024 DBDrawing 269 was accepted as [269] alone while Viewport 268 (id BELOW it, outside the id+1..+8 window) and view 266 still name it (m_dbDrawingId): dangling. Refuse when any surviving Viewport names this drawing
        _nm = ("'m_dbDrawingId': EID(%d)" % int(eid), "'m_ownerDBViewId': EID(%d)" % int(eid))
        _left = [int(k2[0]) for k2, r2 in _xc.get_x(ed.src)['recs'].items() if k2[1] == 'Viewport' and int(k2[0]) not in ids and any(n in str(r2.get('fields')) for n in _nm)]
        if _left: raise EditError('element %d: viewport(s) %s name it but are not part of the delete set this editor reproduces (Revit removes them with the sheet); nothing was changed' % (eid, _left[:5]))
        _tok = 'EID(%d)' % int(eid)      # c6x-rvtwrite item 163b (ESCAPE): Facades 2024 DBDrawing 3652 was accepted as 2 ids while DBViewProject 3651 still named it (raw-dangling 1). Refuse when any surviving record of another class names the drawing
        _named = [int(k2[0]) for k2, r2 in _xc.get_x(ed.src)['recs'].items() if int(k2[0]) not in ids and k2[1] not in ('InitialViewSettings', 'ScheduleInstanceBaseOnSheetsTracker') and _tok in str(r2.get('fields'))]
        if _named: raise EditError('element %d: record(s) %s still name this drawing and are not part of the delete set this editor reproduces; nothing was changed' % (eid, _named[:5]))
        un = []
        for i in ids:
            if cl(i) == 'Viewport':
                m = [l for l in ed.g.e.trace(i)[3] if l[1] == 'Viewport.m_dbViewId']; v = int(_re.search(r'\d+', str(m[0][4])).group(0))
                if v not in ids and v < 2**40 and any(l[1] == 'DBView.m_sheetViewportElemId' for l in ed.g.e.trace(v)[3]): un.append(v)
        ivs = [i for i in allids if cl(i) == 'InitialViewSettings' and any(l[1] == 'InitialViewSettings.m_initialViewId' and int(_re.search(r'\d+', str(l[4])).group(0)) == int(eid) for l in ed.g.e.trace(i)[3])]
        _gone = set(int(x) for x in ids); _pt = _re.compile(r'EID\((\d+)\)')      # c7x-opusmoves 2026-11-28 (ESCAPE, j68): HVAC 2024 sheet 1363532 was accepted as 18 ids while ViewSheetSets 1365990/1521819 still listed the deleted DBDrawing 1363535 (Revit drops it from the set; not reproduced). Net over EVERY deleted id, not only the sheet's own; the fields this branch rewrites (un-placed views' m_sheetViewportElemId, InitialViewSettings) are excluded
        _left2 = []; _vss = []
        for k2, r2 in _xc.get_x(ed.src)['recs'].items():
            i2 = int(k2[0])
            if i2 in _gone or k2[1] == 'InitialViewSettings': continue
            if k2[1] == 'ScheduleInstanceBaseOnSheetsTracker':      # twin c1xdel_sheetS000 925078: Revit removes the (sheet -> placed instances) entry; before 2026-11-28 this class was skipped here and left dangling
                t2 = str(r2.get('fields'))
                if ed.g.W == 8 and _gone & set(int(x) for x in _pt.findall(t2)): _vss.append((i2, 'TRACKER'))
                t2 = _re.sub(r"'m_sheetToCloudsMap': \[.*?\}\}\]|'m_sheetToCloudsMap': \[\]", '', t2) if ed.g.W == 8 else t2
                if _gone & set(int(x) for x in _pt.findall(t2)): _left2.append((i2, k2[1]))
                continue
            t2 = str(r2.get('fields'))
            if i2 in un: t2 = _re.sub(r"'m_sheetViewportElemId': EID\(\d+\)", '', t2)
            if k2[1] in SHEET_LIST_DROPS and ed.g.W == 8:
                _fk = SHEET_LIST_DROPS[k2[1]].split('.')[-1]; t2 = _re.sub(r"'%s': \[[^\]]*\]" % _fk, '', t2)
                if _gone & set(int(x) for x in _pt.findall(str(r2.get('fields')))): _vss.append((i2, SHEET_LIST_DROPS[k2[1]]))
            if _gone & set(int(x) for x in _pt.findall(t2)): _left2.append((i2, k2[1]))
        if _left2: raise EditError('element %d: surviving record(s) %s still name elements of the sheet delete set (Revit removes or rewrites those, e.g. drops the drawing from a ViewSheetSet); this editor does not reproduce that; nothing was changed' % (eid, _left2[:5]))
        _sh = _room_survivor_headers(ed, sorted(_gone), eid, skip={v for v, _ in _vss}) if ed.g.W == 8 else []      # survivors naming a removed id in a header parent list lose it, as in Revit's twin (HVAC 1363463 m_regenOnly drops 1363532); the save path declares them (HDR_DROPS)
        _sh = dict(_sh)
        for v in un:      # twin c1xdel_sheetS000: views taken off the deleted sheet (923315, 923363) lose header flag bit 0x10000 (65546 -> 10), as schedule 921662 does
            Tv = ed.g.template(v); hv = bytearray(_sh.get(v, bytes(Tv['hdr']))); fl = [o2 for n2, o2, e2, v2 in Tv['hlog'] if n2 == 'ElementHeader.m_abFlags4Bytes' and e2 - o2 == 4]
            if len(fl) == 1 and _st.unpack_from('<I', hv, fl[0])[0] & 0x10000:
                _st.pack_into('<I', hv, fl[0], _st.unpack_from('<I', hv, fl[0])[0] & ~0x10000); _sh[v] = bytes(hv); ROOM_HOLDERS.append(int(v))
        ed.delete(*ids)
        for s_, h_ in _sh.items(): ed.g.replace_existing(s_, hdr=h_)
        for v, _fl in _vss: (_drop_tracker_entry if _fl == 'TRACKER' else _drop_from_sheet_set)(ed, v, _gone, *([] if _fl == 'TRACKER' else [_fl]))
        for v in un: ed.set_field(v, 'DBView.m_sheetViewportElemId', b'\xff' * 8, '8s')
        VP_UNPLACED.extend(int(v) for v in un if int(v) not in VP_UNPLACED)      # c7x-opusmoves: the save path declares the un-placed views only when their readout change is exactly the sheet readouts going empty (save._sheet_unplace_only), as for a single viewport delete
        for i in ivs: ed.set_field(i, 'InitialViewSettings.m_initialViewId', b'\xff' * 8, '8s')
        ROOM_HOLDERS.extend(int(i) for i in ivs if int(i) not in ROOM_HOLDERS)      # c7x-opusmoves: declared modified (Structural 2024 921485 product save: InitialViewSettings 246117 was an undeclared change; Revit's twin changes it the same way)
        _path_net(ed, eid, ids)      # c2x-opusmoves q115: the sheet path skipped the net (its own rewritten survivors excluded)
        return ids
    if cls == 'FamilyInstance' and os.environ.get('RVTBALLET_DELETE_TRACKED') == '1':
        _t = _delete_tracked_column(ed, eid)
        if _t is not None: _path_net(ed, eid, _t); return _t      # c2x-opusmoves q118 net
    ids = ed.owned_set(eid); ids = sorted(set(ids) | _orphan_followers(ed, ids))
    _wsh = _room_survivor_headers(ed, ids, eid) if (cls == 'SWall' and ed.g.W == 8 and os.environ.get('RVTBALLET_WALL_HDR_REWRITE', '1') == '1') else []      # c1x-rvtdel 176: wall 585072 (Structural 2024) VM probe 173: survivors that name the wall in header parent lists stay present when the lists drop the ids (Revit's own delete does the same); the save path declares them (HDR_DROPS)
    ed.delete(*ids)
    for s_, h_ in _wsh: ed.g.replace_existing(s_, hdr=h_)
    _dangling_net(ed, eid, ids); return list(ids)


DIMSTYLE_PARTS = ('m_fontId', 'm_categoryId', 'm_tickCategoryId', 'm_centerlinePatternCatId')


def _delete_dimstyle(ed, eid):
    """c7x-opusmoves 2026-11-29 (queue 39): Revit 2024 twin c7tw24_140558 (Construction template, Revit's own Delete of DimensionStyle 140558)
    removes the style + its FontElem (m_fontId) + the 3 CategoryElems it owns (m_categoryId, m_tickCategoryId, m_centerlinePatternCatId) + each
    category's GStyleElem (8 ids), and changes ONE survivor: Family 5292 loses those 8 ElementIdPlusIndex entries from m_familyIds (u32 count +
    12-byte {id8, index4}; 27 -> 19, remaining m_index values kept). Witnessed form only: every other record naming a member, or more than 1 raw
    occurrence of a member id outside the members and the Family lists (its table entry), refuses. 8-byte ids only."""
    import re as _re, struct as _st, rvt_xcache as _xc
    g = ed.g; W = g.W
    if W != 8: raise EditError('element %d is a DimensionStyle: its delete cascade is only witnessed on 8-byte-id files; nothing was changed' % eid)
    R = _xc.get_x(ed.src)['recs']; by = {int(k[0]): (k[1], str(r.get('fields'))) for k, r in R.items()}
    sf = by[eid][1]; parts = {}
    for f in DIMSTYLE_PARTS:
        m = _re.search(r"'%s': EID\((\d+)\)" % f, sf)
        if not m or _noid(int(m.group(1))): raise EditError('element %d is a DimensionStyle without %s: not the witnessed form; nothing was changed' % (eid, f))
        parts[f] = int(m.group(1))
    S = {eid} | set(parts.values())
    if by.get(parts['m_fontId'], ('',))[0] != 'FontElem' or any(by.get(parts[f], ('',))[0] != 'CategoryElem' for f in DIMSTYLE_PARTS[1:]): raise EditError('element %d: DimensionStyle parts are not FontElem/CategoryElem: not the witnessed form; nothing was changed' % eid)
    for f in DIMSTYLE_PARTS[1:]:
        gs = [int(x) for x in _re.findall(r'EID\((\d+)\)', by[parts[f]][1]) if by.get(int(x), ('',))[0] == 'GStyleElem']
        if len(set(gs)) != 1: raise EditError('element %d: category %d has %d graphic styles (witnessed: 1); nothing was changed' % (eid, parts[f], len(set(gs))))
        S.add(gs[0])
    pt = _re.compile(r'EID\((\d+)\)'); fams = []
    for i, (c, t) in by.items():
        if i in S or not S & {int(x) for x in pt.findall(t)}: continue
        if c == 'Family' and not S & {int(x) for x in pt.findall(_re.sub(r"'m_familyIds': \{.*?'m_data': \[[^\]]*\]\}\}", '', t))}: fams.append(i); continue
        raise EditError('element %d is a DimensionStyle whose parts are still named by %s %d: Revit would rewrite or refuse that; nothing was changed' % (eid, c, i))
    for i in S:
        pat = _re.escape(int(i).to_bytes(8, 'little')); tot = sum(len(_re.findall(pat, p_['joined'])) for p_ in g.e.m.parts.values())
        ins = sum(len(_re.findall(pat, bytes(g.template(j)['rec']))) + len(_re.findall(pat, bytes(g.template(j)['hdr']))) for j in sorted(S) + fams)
        if tot - ins > 1: raise EditError('element %d is a DimensionStyle: id %d occurs %d time(s) outside its delete set and family lists (witnessed: 1, its table entry): still in use; nothing was changed' % (eid, i, tot - ins))
    nrecs = {}
    for t in fams:
        T = g.template(t); rec = bytes(T['rec']); L = T['log']
        ent = [(o, e) for n, o, e, v in L if n == 'ElementIdPlusIndex.m_elementId']
        if not ent or any(e - o != 8 or (k and o != ent[0][0] + 12 * k) for k, (o, e) in enumerate(ent)): raise EditError('family %d: m_familyIds not in the witnessed layout; nothing was changed' % t)
        o0 = ent[0][0]; c = _st.unpack_from('<I', rec, o0 - 4)[0]
        if c != len(ent): raise EditError('family %d: m_familyIds count %d != %d entries; nothing was changed' % (t, c, len(ent)))
        es = [rec[o0 + 12 * k:o0 + 12 * k + 12] for k in range(c)]; kept = [x for x in es if _st.unpack_from('<q', x, 0)[0] not in S]
        nrecs[t] = (rec[:o0 - 4] + _st.pack('<I', len(kept)) + b''.join(kept) + rec[o0 + 12 * c:], _hdr_drop_ids(T['hdr'], T['hlog'], sorted(S), W))      # header parent lists lose the ids too (twin: Family 5292 header changed)
    ids = sorted(S); ed.delete(*ids)
    for t, (r, h) in nrecs.items():
        g.replace_existing(t, hdr=h, rec=r) if h is not None else g.replace_existing(t, rec=r); ROOM_HOLDERS.append(int(t))      # declared modified by the save path
    return ids


SHEET_LIST_DROPS = {'ViewSheetSet': 'OrderedViewSheetList.m_dbDrawingIds', 'DBViewSchedule': 'DBViewSchedule.m_mainScheduleInstanceIds'}


def _drop_from_sheet_set(ed, t, gone, field='OrderedViewSheetList.m_dbDrawingIds'):
    """c7x-opusmoves 2026-11-28: Revit's own sheet delete removes the deleted ids from survivor id lists (twins c3xdel_sheet1363532: ViewSheetSets
    1365990/1521819 drop DBDrawing 1363535 from OrderedViewSheetList.m_dbDrawingIds; c1xdel_sheetS000: ViewSheetSets 924989/595944 drop 921488,
    DBViewSchedule 921662 drops ScheduleInstance 921491 from m_mainScheduleInstanceIds): the list (u32 count + 8-byte ids) minus the deleted ids,
    the same ids dropped from the header parent lists; nothing else changes (name, timestamp kept). 8-byte ids only (SHEET_LIST_DROPS)."""
    import struct as _st
    g = ed.g; T = g.template(t); rec = bytes(T['rec']); W = g.W
    m = [(o, e) for n, o, e, v in T['log'] if n == field]
    if W != 8 or len(m) != 1: raise EditError('element %d: id list %s not in the witnessed layout; sheet delete refused, nothing was changed' % (t, field))
    o, e = m[0]; c = _st.unpack_from('<I', rec, o)[0]
    if e - o != 4 + 8 * c: raise EditError('element %d: id list %s length mismatch; sheet delete refused, nothing was changed' % (t, field))
    ids = [_st.unpack_from('<q', rec, o + 4 + 8 * j)[0] for j in range(c)]; kept = [i for i in ids if i not in gone]
    if len(kept) == c: return
    nrec = rec[:o] + _st.pack('<I', len(kept)) + b''.join(_st.pack('<q', i) for i in kept) + rec[e:]
    nh = _hdr_drop_ids(T['hdr'], T['hlog'], sorted(gone), W)      # every removed id, as Revit's survivors (header lists)
    if field == 'DBViewSchedule.m_mainScheduleInstanceIds':      # twin c1xdel_sheetS000 921662: the list goes EMPTY and Revit clears bit 0x10000 of ElementHeader.m_abFlags4Bytes (65546 -> 10); only that witnessed form
        if kept: raise EditError('schedule %d keeps %d other placed instance(s) after the sheet delete: not the witnessed form (list emptied); refused, nothing was changed' % (t, len(kept)))
        fl = [(o2, e2) for n2, o2, e2, v2 in T['hlog'] if n2 == 'ElementHeader.m_abFlags4Bytes']
        if len(fl) != 1 or fl[0][1] - fl[0][0] != 4: raise EditError('schedule %d: header flags not in the witnessed layout; refused, nothing was changed' % t)
        h = bytearray(nh if nh is not None else bytes(T['hdr'])); f0 = _st.unpack_from('<I', h, fl[0][0])[0]
        if not f0 & 0x10000: raise EditError('schedule %d: header flag 0x10000 not set (not the witnessed form); refused, nothing was changed' % t)
        _st.pack_into('<I', h, fl[0][0], f0 & ~0x10000); nh = bytes(h)
    g.replace_existing(t, hdr=nh, rec=nrec) if nh is not None else g.replace_existing(t, rec=nrec)
    ROOM_HOLDERS.append(int(t))      # declared modified by the save path (same list the room cascade uses)


def _drop_tracker_entry(ed, t, gone):
    """c7x-opusmoves 2026-11-28: Revit's sheet delete removes the deleted sheet's entry from ScheduleInstanceBaseOnSheetsTracker.m_sheetToCloudsMap
    (twin c1xdel_sheetS000, Snowdon Structural 2024 tracker 925078: entry (921485 -> {921491}) removed, map count 1 -> 0, both ids dropped from the
    header deletion list; nothing else). Witnessed form only: an entry whose key AND every listed instance are deleted; any other entry that names a
    deleted id, or another layout, is refused. 8-byte ids only."""
    import struct as _st
    g = ed.g; T = g.template(t); rec = bytes(T['rec']); W = g.W; log = T['log']
    mp = [(o, e) for n, o, e, v in log if n == 'ElementsOnSheetsTrackerBase.m_sheetToCloudsMap']
    fi = sorted((o, e, v) for n, o, e, v in log if n == 'std::pair< ElementId, ElementIdSetWrapperClass >.first')
    se = sorted((o, e, v) for n, o, e, v in log if n == 'std::pair< ElementId, ElementIdSetWrapperClass >.second')
    if W != 8 or len(mp) != 1 or len(fi) != len(se): raise EditError('sheets tracker %d: not the witnessed layout; sheet delete refused, nothing was changed' % t)
    o0, e0 = mp[0]; c = _st.unpack_from('<I', rec, o0)[0]
    if c != len(fi) or (fi and fi[0][0] != o0 + 4): raise EditError('sheets tracker %d: map count %d does not match its entries; refused, nothing was changed' % (t, c))
    cut = []; drop = set()
    for (fo, fe, fv), (so, sv_e, sv) in zip(fi, se):
        if so != fe: raise EditError('sheets tracker %d: entry layout not witnessed; refused, nothing was changed' % t)
        k = _st.unpack_from('<q', rec, fo)[0]; n2 = _st.unpack_from('<I', rec, so)[0]
        if sv_e - so != 4 + 8 * n2: raise EditError('sheets tracker %d: entry set length mismatch; refused, nothing was changed' % t)
        mem = [_st.unpack_from('<q', rec, so + 4 + 8 * j)[0] for j in range(n2)]
        hit = ({k} | set(mem)) & gone
        if not hit: continue
        if k not in gone or not set(mem) <= gone: raise EditError('sheets tracker %d: entry %d names deleted and surviving ids; not the witnessed form, refused, nothing was changed' % (t, k))
        cut.append((fo, sv_e)); drop |= {k} | set(mem)
    if not cut: return
    nrec = bytearray(rec)
    for a0, b0 in sorted(cut, reverse=True): del nrec[a0:b0]
    _st.pack_into('<I', nrec, o0, c - len(cut))
    nh = _hdr_drop_ids(T['hdr'], T['hlog'], sorted(drop | set(gone)), W)
    g.replace_existing(t, hdr=nh, rec=bytes(nrec)) if nh is not None else g.replace_existing(t, rec=bytes(nrec))
    ROOM_HOLDERS.append(int(t))


def _orphan_followers(ed, ids):
    """elements Revit deletes because EVERY element they reference is in the delete set (c2x-opusmoves 2026-11-27, Revit twins
    opm_fldelw25_935216 = Snowdon Structural 2025 floor 935216: + PostedWarningElem 935542 (m_ids [floor]) + RadialDims 935540/935541
    (GeomRef.m_elemId = one sketch curve each); opm_rmdel25_302644: room warning). Only these two classes and only when all their
    references go; a warning or radial dimension that also names a survivor is left for _dangling_net to refuse."""
    import re as _re, rvt_xcache as _xc
    gone = {int(i) for i in ids}; out = set(); num = lambda t: {int(x) for x in _re.findall(r'EID\((\d+)\)', t)}
    for k, r in _xc.get_x(ed.src)['recs'].items():
        c = k[1]; i = int(k[0])
        if i in gone or c not in ('PostedWarningElem', 'RadialDim', 'CopyWatchProperties'): continue
        s = str(r.get('fields'))
        if c == 'CopyWatchProperties':      # c6x-opusfams 2026-12-03 (item 88): Revit twin of_lkdelI (Snowdon HVAC 2024, Delete(RvtLinkInstance 1525764)) removes
            # the instance AND its Copy/Monitor record 1525765 (every m_elemId = the instance; it also names the link type and host elements, which stay); 0 survivors change
            refs = {int(x) for x in _re.findall(r"'m_elemId': EID\((\d+)\)", s)}
        elif c == 'PostedWarningElem':
            m = _re.search(r"'m_(?:room)?[iI]ds': \[([^\]]*)\]", s); refs = num(m.group(1)) if m else set()
        else: refs = {int(x) for x in _re.findall(r"'m_elemId': EID\((\d+)\)", s)}
        refs = {x for x in refs if not _noid(x)}
        if refs and refs <= gone: out.add(i)
    return out | _type_previews(ed, gone)


def _type_previews(ed, ids):
    """c7x-opusmoves 2026-11-29: a type's own preview element. Revit twin c7tw24_7030 (Construction 2024 CompoundCeilingType 7030): Revit removes
    the type AND LegendComponent 141073, which the type names as m_previewElemId and which names the type back as m_componentType; nothing else
    changes. Only that exact pair: a LegendComponent placed in a legend view (not the preview) is left for _dangling_net to refuse."""
    import re as _re, rvt_xcache as _xc
    gone = {int(i) for i in ids}; R = _xc.get_x(ed.src)['recs']; by = {int(k[0]): (k[1], r) for k, r in R.items()}; out = set()
    for i in gone:
        c, r = by.get(i, (None, None))
        if r is None: continue
        m = _re.search(r"'m_previewElemId': EID\((\d+)\)", str(r.get('fields')))
        if not m: continue
        pv = int(m.group(1)); pc, pr = by.get(pv, (None, None))
        if pv in gone or pc != 'LegendComponent': continue
        t = _re.search(r"'m_componentType': EID\((\d+)\)", str(pr.get('fields')))
        if t and int(t.group(1)) == i: out.add(pv)
    return out


def _attach_net(ed, eid, ids):
    """c2x-opusmoves q75b (ESCAPE, opt-in delete): a column attachment cell (FamilyInstance m_cellList, m_targetId = roof/floor/beam) names its
    host; the floor/roof/sheet delete paths do not run _dangling_net (they rewrite survivors themselves), so nothing checked it. Twin
    c2colD24 (Autodesk 2024 Construction template, column 301553 top attached to roof 301556): deleting the roof was accepted and the column
    kept naming it. Revit detaches the column (rewrites the cell); the writer cannot, so any delete whose set is named by a survivor's
    m_targetId is refused."""
    import re as _re3, rvt_xcache as _xc3
    gone = set(int(x) for x in ids) | set(getattr(ed, '_deleted_ids', ())); pt = _re3.compile(r"'m_targetId': (?:EID\()?(\d+)")
    bad = [int(k[0]) for k, r in _xc3.get_x(ed.src)['recs'].items() if int(k[0]) not in gone and gone & set(int(x) for x in pt.findall(str(r.get('fields'))))]
    if bad: raise EditError('element %d: %d surviving element(s) (%s) are attached to an element of its delete set (ColumnAttachment m_targetId); Revit detaches them and rewrites their attachment cell, this editor does not; nothing was changed' % (eid, len(bad), bad[:6]))

def _rewritten(ed):
    """c2x-opusmoves q115: records this apply rewrote (Editor.modify pending + Generator.replace_existing): their SOURCE fields are stale,
    so the dangling net skips them (the path that rewrote them is responsible for what they now name)."""
    return set(int(x) for x in getattr(ed, 'pending', {})) | set(getattr(ed, '_rewritten', ()))


def _path_net(ed, eid, ids):
    """c2x-opusmoves q115 (ESCAPE): the floor / footprint-roof / sheet delete paths returned without a dangling net. Autodesk 2024
    Construction template + Revit-made roof (twin c2colC24): roof 301556 delete was ACCEPTED leaving 30 references in 11 survivors (10 sketch
    LinearDimStrings naming the VarSketch/curves, a Curtain Panels instance with m_hostId = the roof). Column attachments first (specific
    message), then the generic net without the survivors this path rewrote itself."""
    _attach_net(ed, eid, ids); _dangling_net(ed, eid, ids, skip=_rewritten(ed))


def _dangling_net(ed, eid, ids, skip=()):
    """c6x-rvtwrite item 170 (ESCAPE): Site 2024 DBViewPlan 32 was accepted as 15 ids while ExtentElem 32241/1241705 and SunAnnotationElem 153047/1241707 still named removed ids (raw-dangling 4, tools/rvt_dangling_raw.py). Generic net for the view and owned_set paths: refuse when a surviving record's fields name any id of the delete set (raised after the in-memory delete; apply_full discards the session on EditError, nothing is written)."""
    import re as _re2, rvt_xcache as _xc2
    gone = set(int(x) for x in ids) | set(getattr(ed, '_deleted_ids', ())); pt = _re2.compile(r'EID\((\d+)\)')
    bad = [int(k2[0]) for k2, r2 in _xc2.get_x(ed.src)['recs'].items() if int(k2[0]) not in gone and int(k2[0]) not in skip and gone & set(int(x) for x in pt.findall(str(r2.get('fields'))))]
    if bad: raise EditError('element %d: %d surviving record(s) (%s) still name elements of its delete set; Revit would cascade or rewrite them and this editor does not reproduce that; nothing was changed' % (eid, len(bad), bad[:5]))


FAMRENAME_DONE = []      # c4x-opusyears 237: (family eid, old name, new name) of every family renamed in this apply; save.derived_echoes accepts its types' 'Family Name' echo (old -> new exactly)
COPAIR_DONE = []      # c4x-opusyears 227: (surrogate eid, type eid, new name) of every FamSymSurrogate co-renamed with its type in this apply; the save path declares them modified after checking the output name
MOVE_EXTRA = []      # c7x-opusmoves: sketch + boundary lines that a roof/floor move rewrites with its element (declared modified by the save path)
HDR_DROPS = {}      # c2x-opusmoves 2026-11-27: {survivor: removed ids dropped from its header parent lists} (header-only change, Revit twin opus_delroom26 76001); the save path declares it as manifest header_parent_drops, which savegate verifies byte-exactly
ROOM_HOLDERS = []      # c3x-opusjudge 2026-11-22: plan holders (AreaSchemePlanTopologies 2024 / AllPlanTopologies 2026) whose PlanTopology entry _delete_room removed in this apply; the save path declares them modified (Revit 2026 twin opus_delroom26 changes exactly that entry of 441)


def _delete_tracked_column(ed, eid):
    """c4x-rvtdiff 332 (opt-in RVTBALLET_DELETE_TRACKED=1 until VM-judged): Revit-made delete of an API-placed column (twin c4x_cgdel, grids1 2024, column 301601) removes its pair from the
    GCSTracker m_colGridMap (u32 count -1, the 16-byte entry id + empty array + type), drops the id from the tracker's header parent lists and from the Latest/ElemTable lists. Only the
    witnessed form is handled: ONE tracker, one entry, EMPTY m_gridIntRefArray (16 B). Returns None when no tracker names the column (caller continues the generic path)."""
    import struct as _st, rvt_xcache
    g = ed.g; X = rvt_xcache.get_x(ed.src)['recs']; W = g.W; needle = 'EID(%d)' % int(eid)
    trk = [int(k[0]) for k, r in X.items() if k[1] == 'GCSTracker' and needle in str(r.get('fields'))]
    if not trk: return None
    if len(trk) != 1: raise EditError('column %d is named by %d GCSTracker records; not the witnessed layout, nothing was changed' % (eid, len(trk)))
    t = trk[0]
    if g.e.trace(t)[0] != g.pn: raise EditError('GCSTracker %d lives in another partition than this save edits; refused, nothing was changed' % t)
    T = g.template(t); rec = bytes(T['rec']); log = T['log']
    fi = [(o, e) for n, o, e, v in log if n == 'std::pair< ElementId, GridsForColumn >.first' and str(v) == needle]
    mp = [(o, e) for n, o, e, v in log if n == 'GCSTracker.m_colGridMap']
    nfirst = sum(1 for n, o, e, v in log if n == 'std::pair< ElementId, GridsForColumn >.first')
    if len(fi) != 1 or len(mp) != 1: raise EditError('GCSTracker %d: no single entry for column %d; refused, nothing was changed' % (t, eid))
    k = fi[0][0]; ty = [(o, e) for n, o, e, v in log if n == 'GridsForColumn.m_gridIntRefType' and o == k + 12]
    arr = [v for n, o, e, v in log if n == 'GridsForColumn.m_gridIntRefArray' and o == k + 8]
    if not ty or ty[0][1] - k != 16 or len(arr) != 1 or str(arr[0]) != '[]': raise EditError('column %d is on a grid intersection (non-empty GridsForColumn entry): Revit rewrites the grid references on delete and this editor does not reproduce that; nothing was changed' % eid)
    cnt = _st.unpack_from('<I', rec, mp[0][0])[0]
    if cnt != nfirst or mp[0][0] + 4 != min(o for o, e in [fi[0]] + [(o2, e2) for n2, o2, e2, v2 in log if n2 == 'std::pair< ElementId, GridsForColumn >.first']): raise EditError('GCSTracker %d: map count %d does not match its entries (%d); refused, nothing was changed' % (t, cnt, nfirst))
    nrec = bytearray(rec[:k] + rec[k + 16:]); _st.pack_into('<I', nrec, mp[0][0], cnt - 1)
    nh = _hdr_drop_ids(T['hdr'], T['hlog'], [eid], W)
    ed.delete(int(eid)); g.replace_existing(t, hdr=nh, rec=bytes(nrec))
    ROOM_HOLDERS.append(int(t))      # the save path declares every rewritten holder record as modified (same list the room cascade uses)
    return [int(eid)]


LEVEL_CASCADE_CLASSES = frozenset(('Level', 'DBViewPlan', 'DBDrawing', 'Viewport', 'Viewer', 'ExtentElem', 'SketchPlane', 'SketchGrid',
                                   'SunAndShadowSettings', 'SunAnnotationElem'))      # what VM-PASS level deletes removed (see _delete_level)


def _delete_level(ed, lv):
    """Level delete with Revit's cascade (opt-in RVTBALLET_DELETE_LEVEL_CASCADE=1 until our output is VM-judged). Revit twin opm_lvldel26 (Construction 2026
    template, level 5855): removed = the level + cascade(each plan view generated by it) (view-owned extent, viewer, viewport, drawing, sketch plane, sun
    settings, SketchGrid); survivors rewritten by tools/rvt_level_delete_rules.py: A section ExtentElem pair drop, B plan view range re-anchor to the view's
    own level, C SketchPlane datum ref -> DummyPlaneRef, D SunAndShadowSettings.m_idLevel -> -1 (twin opm_lvldel26_5943), E plan view underlay cleared (twin opm_lvldel26_355). Anything else that names the level or a removed id (placed elements, hosted levels, other
    views' references) is refused, nothing changed. 4-byte ids (Revit 2020-2023) only with RVTBALLET_PRE2024_OPS=1."""
    import re as _re, struct
    tl = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools')
    if tl not in sys.path: sys.path.insert(0, tl)
    import rvt_level_delete_rules as LR, rvt_xcache
    w = _field_w(ed, lv, 'Element.m_id')[1]
    if w not in (4, 8): raise EditError('level %d: element id width unknown; refused, nothing changed' % lv)
    if w == 4 and os.environ.get('RVTBALLET_PRE2024_OPS') != '1': raise EditError('level %d: level delete on 4-byte-id files (Revit 2020-2023) needs RVTBALLET_PRE2024_OPS=1 until Revit-VM proof; refused, nothing changed' % lv)
    if w == 4 and os.environ.get('RVTBALLET_LEVEL_DELETE_ANY_4B') != '1':      # c7x-opusmoves 2026-11-23: Revit VM (j20/j20r) on Construction templates: 2023 5/5 PASS; 2021 level 5943 CorruptModelException and 5877 open hangs (5 timeouts on the same bytes), 2022 5877/5913 no result, although every offline check passed. Cause unknown: only 2023 accepted
        try: fy = _src_year(ed.src)
        except Exception: fy = None
        if fy != 2023: raise EditError('level %d: level delete on Revit %s files failed in the Revit VM on some levels (corrupt or hang on open) although every offline check passed; only 2023 and 2024-2026 are accepted; refused, nothing changed' % (lv, fy or 'unknown'))
    cls = lambda i: ed.g.e.trace(i)[2].get('class')
    deps = set(ed.dependents(lv))
    recs = {int(k[0]): (str(k[1]), str(r.get('fields'))) for k, r in rvt_xcache.get_x_ro(ed.src)['recs'].items()}
    gv = "'m_genElemId': EID(%d)" % lv      # every plan view generated by the level dies with it (not only those in the level's header dependents: 2024 template level 5877 / view 5878)
    views = sorted({d for d in deps if cls(d) == 'DBViewPlan'} | {i for i, (c, s) in recs.items() if c == 'DBViewPlan' and gv in s})
    views = [v for v in views if _field64(ed, v, 'DBView.m_genElemId') == lv]
    gone = {lv}
    for v in views: gone |= set(ed.cascade(v))
    # c2x-opusmoves 2026-11-27: the header-list cascade can run far past the view (Technical school 2021 level 3388: plan view 3390 -> Family 3378,
    # 13 FamilySymbols, FontElems, GStyleElems, PenWidthTableElem, DimensionStyles = 174 ids; Revit VM CorruptModelException j46, and Revit's own
    # Delete of 3388 throws 'One or more of the elementIds cannot be deleted', twin j58). Only the classes of VM-PASS level deletes (Construction
    # templates 5877/5943/355, 2021-2026) may go; anything else is refused, nothing changed.
    _ok = LEVEL_CASCADE_CLASSES; _xc = sorted({c for c in map(cls, gone) if c not in _ok})
    if _xc: raise EditError('level %d: the delete would also remove %d element(s) of class(es) %s through header deletion lists (families, types, styles or annotations; Revit does not delete those with a level and refuses some of them); refused, nothing changed' % (lv, sum(1 for i in gone if cls(i) not in _ok), ', '.join(_xc[:8])))
    pat = _re.compile(r'EID\((\d+)\)'); bad = []; surv = set(deps - gone)
    for i, (c, s) in recs.items():
        if i in gone: continue
        hit = {int(x) for x in pat.findall(s)} & gone
        if hit == {lv}: surv.add(i)      # names only the level: a survivor the rules must cover (e.g. a plan view range, twin view 4664)
        elif hit: bad.append((i, c, sorted(hit)[:3]))
    surv = sorted(surv)
    if bad: raise EditError('level %d: %d record(s) still name the level or its removed views (%s); Revit rewrites those and this editor does not; nothing changed' % (lv, len(bad), bad[:4]))
    elev = lambda i: struct.unpack_from('<3d', _body(ed, i), [l for l in ed.g.e.trace(i)[3] if l[1] == 'Plane.m_origin'][0][2])[2]
    plan = []; detached = set(); swaps = {}
    for s in surv:
        c = cls(s)
        try:
            if c == 'ExtentElem': rec, sp = LR.rule_a_spans(ed.g, s, lv, w)
            elif c == 'DBViewPlan':
                vl = _field64(ed, s, 'DBView.m_genElemId')
                if vl is None or _noid(vl) or vl in gone or cls(vl) != 'Level': raise ValueError('view level %s' % vl)
                rec, sp = LR.rule_b_spans(ed.g, s, lv, vl, {lv: elev(lv), vl: elev(vl)}, w)
                sp = sp + LR.rule_e_spans(ed.g, s, lv, w)[1]      # E underlay (twin opm_lvldel26_355)
            elif c == 'SketchPlane': rec, sp = LR.rule_c_spans(ed.g, s, lv, w); detached.add(s)
            elif c == 'SunAndShadowSettings': rec, sp = LR.rule_d_spans(ed.g, s, lv, w)
            elif c == 'EnergyDataSettings':      # F: ground plane -> lowest remaining Level id (twins opm_lvldel26_355, opm_gp26_5877/5913/2607)
                if os.environ.get('RVTBALLET_LEVEL_DELETE_GROUNDPLANE') != '1': raise ValueError('the level is the energy-analysis ground plane: rule F (lowest remaining level, twins opm_lvldel26_355/opm_gp26_*) matches Revit record for record, but the Revit VM (j22, 2023-2026, 2 runs each) reads one untouched element differently (viewer 2611 of the Level 2 plan) than after Revit\'s own delete; research only (RVTBALLET_LEVEL_DELETE_GROUNDPLANE=1)')
                rest = sorted(i for i, (cc, _) in recs.items() if cc == 'Level' and i not in gone)
                if not rest: raise ValueError('no level left for the energy ground plane')
                rec, sp = LR.rule_f_spans(ed.g, s, lv, rest[0], w); swaps[s] = (lv, rest[0])
            else: raise ValueError('no rule for %s' % c)
        except (ValueError, AssertionError, IndexError, KeyError) as x: raise EditError('level %d: survivor %d (%s) has a layout the level-delete rules do not cover (%s); refused, nothing changed' % (lv, s, c, x))
        if not sp: raise EditError('level %d: survivor %d (%s) names the level but no rule edit applies; refused, nothing changed' % (lv, s, c))
        plan.append((s, ed.g.e.trace(s)[1], sp))
    hdrs = _level_survivor_headers(ed, gone, lv, detached, swaps)
    ROOM_HOLDERS.extend(s for s, _, _ in plan)      # c2x-opusmoves 2026-11-27: survivors rewritten by the twin rules A-F are declared modified (the product gate refused every level delete: 'changed el:2309 ...' undeclared)
    for s, base, sp in plan: ed._rec_edit(s, [(base + o, n, b) for o, n, b in sp])
    ed.delete(*sorted(gone))
    for s, h in hdrs: ed.g.replace_existing(s, hdr=h)
    return sorted(gone)


def _hdr_swap_id(hdr, hlog, old, new, W):
    """header bytes with id OLD replaced by NEW in every ElementParents id list (u32 count + W-byte ids; deduplicated, sorted as signed ids
    like Revit writes them), or None if no list names OLD"""
    import struct as _st
    h = bytearray(hdr); ob = int(old).to_bytes(W, 'little', signed=int(old) < 0); hit = False
    for n, o, e, v in sorted(hlog, key=lambda t: -t[1]):      # back to front so offsets stay valid
        if not n.startswith('ElementParents.') or e - o < 4: continue
        c = _st.unpack_from('<I', h, o)[0]
        if e - o != 4 + c * W: continue
        ids = [bytes(h[o + 4 + j * W:o + 4 + (j + 1) * W]) for j in range(c)]
        if ob not in ids: continue
        vals = sorted({int.from_bytes(x, 'little', signed=True) for x in ids if x != ob} | {int(new)})
        h[o:e] = _st.pack('<I', len(vals)) + b''.join(v_.to_bytes(W, 'little', signed=True) for v_ in vals); hit = True
    return bytes(h) if hit else None


def _hdr_follow(ed, eid, old, new, what):
    """the header parent lists of EID follow a reference change OLD -> NEW made in its record (Revit pair c1xeid: an ElementId type parameter
    579117 -> 579118 also turns 579117 into 579118 in the symbol's m_deletion; a change_type does the same for the type). One header change
    per element per save (a second would rewrite the original header and lose the first). RVTBALLET_HDR_FOLLOW=0 disables (old behaviour)."""
    if os.environ.get('RVTBALLET_HDR_FOLLOW', '1') != '1' or os.environ.get('RVTBALLET_CHANGETYPE_HDR', '1') != '1': return
    g = ed.g; done = ed.__dict__.setdefault('_hdr_followed', set())
    if eid in done: raise EditError('element %d: a second %s in the same save would also rewrite its header parents; save the first change, then make the next; nothing was changed' % (eid, what))
    if g.e.trace(eid)[0] != g.pn: raise EditError('element %d lives in another partition than this save edits: its header parents cannot follow the %s; refused, nothing was changed' % (eid, what))
    T = g.template(eid); nh = _hdr_swap_id(T['hdr'], T['hlog'], old, new, g.W)
    if nh is not None: g.replace_existing(eid, hdr=nh); done.add(eid)


def _hdr_drop_ids(hdr, hlog, ids, W):
    """header bytes with the ids removed from every ElementParents id list (u32 count + W-byte ids), or None if nothing names them.
    Revit's own deletes do exactly this to survivors: twins opm_lvldel26 / _5943 / _355, 47 of 48 lists = base list minus the deleted ids"""
    import struct as _st
    h = bytearray(hdr); drop = {int(i).to_bytes(W, 'little', signed=int(i) < 0) for i in ids}; hit = False
    for n, o, e, v in sorted(hlog, key=lambda t: -t[1]):      # back to front so offsets stay valid
        if not n.startswith('ElementParents.') or e - o < 4: continue
        c = _st.unpack_from('<I', h, o)[0]
        if e - o != 4 + c * W: continue
        keep = [bytes(h[o + 4 + j * W:o + 4 + (j + 1) * W]) for j in range(c)]; kept = [x for x in keep if x not in drop]
        if len(kept) != c: h[o:e] = _st.pack('<I', len(kept)) + b''.join(kept); hit = True
    return bytes(h) if hit else None


def _level_survivor_headers(ed, gone, lv, detached=(), swaps=None):
    """(survivor, new header) for every surviving element whose header parent lists name a removed id. Without this the survivors keep the deleted
    level/views in m_deletion and Revit deletes them on load (27 of 27 earlier level-delete outputs, tools/rvt_survivor_parents.py). One exception in the
    twins: level 355's delete re-points survivor 85321 to another level instead (355 stays refused for its energy ground plane). detached = SketchPlanes
    re-pointed by rule C: Revit also sets header flag bit 0x2000 (ElementHeader.m_abFlags4Bytes 0x081a -> 0x281a, twin opm_lvldel26 SketchPlane 11872;
    in that class no other element has the bit)."""
    tl = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools')
    if tl not in sys.path: sys.path.insert(0, tl)
    import rvt_survivor_parents as SP
    g = ed.g; alive = set(int(i) for i in g.e.m.ids) - set(gone)
    hits = SP.header_hits(g, sorted(gone), alive)
    if any(g.e.trace(s)[0] != g.pn for s, _, _ in hits): raise EditError('level %d: a survivor that names the level in its header lives in another partition; refused, nothing changed' % lv)
    out = []
    for s in sorted({h[0] for h in hits}):
        if s in getattr(ed, 'ex_hdr', {}): raise EditError('level %d: survivor %d header is already being rewritten by another op of this save; refused, nothing changed' % (lv, s))
        T = g.template(s)
        if s in (swaps or {}):      # rule F survivor (EnergyDataSettings): Revit swaps the level for the new ground plane in its header lists instead of dropping it (twin 85321)
            nh = _hdr_swap_id(T['hdr'], T['hlog'], swaps[s][0], swaps[s][1], g.W)
            if nh is not None: nh = _hdr_drop_ids(nh, T['hlog'], set(gone) - {swaps[s][0]}, g.W) or nh
        else: nh = _hdr_drop_ids(T['hdr'], T['hlog'], gone, g.W)
        if nh is None: raise EditError('level %d: survivor %d names a removed id in its header but not in a plain id list; refused, nothing changed' % (lv, s))
        if s in detached: nh = _hdr_or_flag(nh, g, lv, s, 0x2000)
        if s in detached or s in (swaps or {}): ROOM_HOLDERS.append(int(s))      # not a pure parent-list drop: declared modified (its record changes too)
        else: HDR_DROPS[int(s)] = sorted(int(h[2]) for h in hits if h[0] == s)      # header-only survivor: savegate checks the exact drop
        out.append((s, nh))
    for s in sorted(set(detached) - {h[0] for h in hits}): raise EditError('level %d: SketchPlane %d is re-pointed but its header does not name the level; not the witnessed layout, refused, nothing changed' % (lv, s))
    return out


def _hdr_or_flag(hdr, g, lv, s, bit):
    import struct as _st
    e = g.e; e.m.dec.log = []; e.m.dec.trace = True; e.m.dec.record(b'\0\0\0\0' + bytes(hdr), 0, True)
    fo = [l[2] - 4 for l in e.m.dec.log if l[1] == 'ElementHeader.m_abFlags4Bytes' and l[3] - l[2] == 4]
    if len(fo) != 1: raise EditError('level %d: survivor %d header flags not found; refused, nothing changed' % (lv, s))
    h = bytearray(hdr); _st.pack_into('<I', h, fo[0], _st.unpack_from('<I', h, fo[0])[0] | bit); return bytes(h)


def _delete_room(ed, eid):
    """Revit's own room delete, learnt from the Revit-made witness c1xdel_room583143 (Structural 2024, the only room on its level): removed = the room,
    its RoomTag(s) and the level's LevelRoomPlan; the plan's holder (AreaSchemePlanTopologies, LevelRoomPlan.m_planId) loses exactly that level's
    73-byte PlanTopology entry (u32 count before the entries -1, rest byte-identical) and its header id lists drop the deleted ids. Refused when another
    room shares the level (Revit's plan update for that case is not witnessed) or when the entry is not the empty-cache form seen in the witness."""
    import re as _re, struct as _st, rvt_xcache
    g = ed.g; X = rvt_xcache.get_x(ed.src)['recs']; W = g.W
    num = lambda v: [int(x) for x in _re.findall(r'EID\((\d+)\)', str(v))]
    lv = [l for l in g.e.trace(eid)[3] if l[1] == 'Element.m_assocLevelId']
    lvl = num(lv[0][4])[0] if lv and num(lv[0][4]) else None
    if lvl is None or _noid(lvl): raise EditError('room %d has no level (Element.m_assocLevelId): the room-delete cascade is only witnessed for a placed room; nothing was changed' % eid)
    others = [int(k[0]) for k, r in X.items() if k[1] == 'RoomElem' and int(k[0]) != int(eid) and ("'m_assocLevelId': EID(%d)" % lvl) in str(r.get('fields'))]
    if others: raise EditError('room %d shares level %d with %d other room(s) (%s): Revit\'s update of the shared LevelRoomPlan is not witnessed, so the delete is refused; nothing was changed' % (eid, lvl, len(others), others[:3]))
    tags = [int(k[0]) for k, r in X.items() if k[1] == 'RoomTag' and ('EID(%d)' % int(eid)) in str(r.get('fields'))]
    plans = [int(k[0]) for k, r in X.items() if k[1] == 'LevelRoomPlan' and ("'m_levelId': EID(%d)" % lvl) in str(r.get('fields'))]
    if len(plans) > 1: raise EditError('room %d: %d LevelRoomPlans name level %d (%s); not the witnessed layout, nothing was changed' % (eid, len(plans), lvl, plans))
    # c2x-opusmoves 2026-11-27: Revit twin opm_rmdel25_302644 (2025 Construction template + API room) also removes PostedWarningElem 302646
    # (m_pWarning.m_roomIds == [the room], 'room not enclosed'); we left it naming a deleted room. A warning that names only this room goes with
    # it; one that also names other rooms is not witnessed and is refused.
    warns = []
    for k, r in X.items():
        if k[1] != 'PostedWarningElem': continue
        s_ = str(r.get('fields')); hit = 'EID(%d)' % int(eid)
        if hit not in s_: continue
        m_ = _re.search(r"'m_roomIds': \[([^\]]*)\]", s_); rids = set(num(m_.group(1))) if m_ else None
        if rids != {int(eid)} or len(set(num(s_)) - {int(k[0]), int(eid)} - {i for i in num(s_) if _noid(i)}) > 0:
            raise EditError('room %d: warning %d (PostedWarningElem) names the room together with other elements (%s); Revit\'s update of such a warning is not witnessed; refused, nothing was changed' % (eid, int(k[0]), sorted(set(num(s_)) - {int(k[0])})[:5]))
        warns.append(int(k[0]))
    _mem = [int(k[0]) for k, r in X.items() if k[1] == 'FamilyInstance' and _re.search(r"'m_id(?:Room|Space)': EID\(%d\)" % int(eid), str(r.get('fields')))]      # c7x-opusmoves q98c
    if _mem: raise EditError('room %d: %d family instance(s) store it as their room/space (FamInstDesignPropertyManager m_idRoom/m_idSpace, e.g. %s); Revit\'s update of them on a room delete is not witnessed and a byte delete would leave them naming a missing room; refused, nothing was changed' % (eid, len(_mem), _mem[:4]))
    ids = sorted({int(eid)} | set(tags) | set(plans) | set(warns))
    if plans:
        pl = plans[0]; hl = [l for l in g.e.trace(pl)[3] if l[1] == 'LevelRoomPlan.m_planId']
        holder = num(hl[0][4])[0] if hl else None
        if holder is None or _noid(holder): raise EditError('LevelRoomPlan %d has no plan holder; nothing was changed' % pl)
        _pn = {x: g.e.trace(x)[0] for x in (pl, holder) + tuple(tags)}      # c2x-opusmoves 2026-11-26: Snowdon Structural 2025 stores LevelRoomPlan 582607 and holder 4909 in Partitions/24, the room in /22; the backend edits one partition per save (was an IndexError in template())
        if any(v != g.pn for v in _pn.values()): raise EditError('room %d: its cascade spans partitions (room in %s; %s): a delete across two partitions is not supported, refused; nothing was changed' % (eid, g.pn, ', '.join('%d in %s' % kv for kv in sorted(_pn.items()) if kv[1] != g.pn)))
        T = g.template(holder); rec = bytes(T['rec']); log = T['log']
        starts = [o for n, o, e, v in log if n == 'PlanTopology.m_elevOffset']; ent = [o for n, o, e, v in log if n == 'PlanTopology.m_levelRoomPlanId' and num(v) == [pl]]
        if len(ent) != 1 or not starts: raise EditError('plan holder %d: no single PlanTopology entry for LevelRoomPlan %d; nothing was changed' % (holder, pl))
        k = max(s for s in starts if s <= ent[0]); nxt = [s for s in starts if s > k]; end = nxt[0] if nxt else max(e for n, o, e, v in log if n.startswith('PlanTopology.'))
        cnt_at = starts[0] - 4; cnt = _st.unpack_from('<I', rec, cnt_at)[0]
        empt = [v for n, o, e, v in log if k <= o < end and n.split('.')[-1] in ('m_segments', 'm_circuits', 'm_components', 'm_rooms', 'm_unusedItems', 'm_rbSeedCache')]
        if cnt != len(starts) or end - k != 73 or len(empt) != 6 or any(str(v) != '[]' for v in empt):
            raise EditError('plan holder %d: PlanTopology list is not the witnessed form (count %d, entries %d, entry %d B, caches %s); nothing was changed' % (holder, cnt, len(starts), end - k, empt))
        nrec = bytearray(rec[:k] + rec[end:]); _st.pack_into('<I', nrec, cnt_at, cnt - 1)
        hdr = bytearray(T['hdr']); drop = {i.to_bytes(W, 'little') for i in ids}
        for n, o, e, v in sorted(T['hlog'], key=lambda t: -t[1]):      # id lists in the header (u32 count + ids): remove the deleted ids, back to front so offsets stay valid
            if not n.startswith('ElementParents.') or str(v) in ('[]', '0', '1') or not num(v): continue
            c = _st.unpack_from('<I', hdr, o)[0]
            if e - o != 4 + c * W: continue
            keep = [hdr[o + 4 + j * W:o + 4 + (j + 1) * W] for j in range(c)]; kept = [x for x in keep if bytes(x) not in drop]
            if len(kept) != c: hdr[o:e] = _st.pack('<I', len(kept)) + b''.join(kept)
        _lastroom = not any(k2[1] == 'RoomElem' and int(k2[0]) not in ids for k2 in X)
        if _lastroom and W == 8: hdr = _room_holder_last_hdr(T, bytes(hdr), lvl, _src_year(ed.src))
        surv = _room_survivor_headers(ed, ids, eid, skip={int(holder)})
        ed.delete(*ids); g.replace_existing(holder, hdr=bytes(hdr) if bytes(hdr) != T['hdr'] else None, rec=bytes(nrec))
        for s, h in surv: g.replace_existing(s, hdr=h)
        ROOM_HOLDERS.append(int(holder))
    else:
        surv = _room_survivor_headers(ed, ids, eid)
        ed.delete(*ids)
        for s, h in surv: ed.g.replace_existing(s, hdr=h)
    return ids


def _room_holder_last_hdr(T, hdr, lvl, year):
    """c7x-opusmoves 2026-11-28: when the LAST room of the file goes, Revit also resets the plan holder's regen metadata (twins opm_rmdel24_301553,
    opm_rmdel25_302644, opus_delroom26, all holder 441 on Construction templates, room on level 5943): ElementParents.m_regenWildcards cut to its
    first entry, m_hasNonDetermRegenChildren 1 -> 0, ElementHeader.m_abFlags4Bytes bit 0x1000 cleared (6170 -> 2074); 2024/2025 also drop the room's
    level from m_deletion (2026 keeps it). Applied on the header already stripped of the deleted ids; fields located by re-walking the stripped
    lists from the template offsets. Other years / layouts: returned unchanged (the earlier, VM-passed behaviour)."""
    import struct as _st
    if year not in (2024, 2025, 2026): return hdr
    hl = {n: (o, e) for n, o, e, v in T['hlog'] if n.startswith('ElementParents.') or n == 'ElementHeader.m_abFlags4Bytes'}
    need = ('ElementHeader.m_abFlags4Bytes', 'ElementParents.m_deletion', 'ElementParents.m_regenWildcards', 'ElementParents.m_hasNonDetermRegenChildren')
    if not all(k in hl for k in need): return hdr
    h = bytearray(hdr); fo = hl['ElementHeader.m_abFlags4Bytes'][0]
    # walk the (possibly shortened) ElementParents lists in order: u32 count + W-byte ids, wildcards u32 count + u16 refs, final u8 flag
    order = sorted((o, n) for n, (o, e) in hl.items() if n.startswith('ElementParents.'))
    p = order[0][0]; pos = {}
    for o, n in order:
        pos[n] = p
        if n == 'ElementParents.m_hasNonDetermRegenChildren': p += 1; continue
        c = _st.unpack_from('<I', h, p)[0]; p += 4 + c * (2 if n == 'ElementParents.m_regenWildcards' else 8)
    if p != len(h) or h[pos['ElementParents.m_hasNonDetermRegenChildren']] != 1: return hdr
    f = _st.unpack_from('<I', h, fo)[0]
    if not f & 0x1000: return hdr
    # back to front: flag byte, wildcards, deletion (level), header flags
    h[pos['ElementParents.m_hasNonDetermRegenChildren']] = 0
    w = pos['ElementParents.m_regenWildcards']; c = _st.unpack_from('<I', h, w)[0]
    if c > 1: h[w:w + 4 + 2 * c] = _st.pack('<I', 1) + bytes(h[w + 4:w + 6])
    if year in (2024, 2025) and lvl is not None:
        d = pos['ElementParents.m_deletion']; c = _st.unpack_from('<I', h, d)[0]
        ids = [bytes(h[d + 4 + 8 * j:d + 12 + 8 * j]) for j in range(c)]; kept = [x for x in ids if int.from_bytes(x, 'little') != int(lvl)]
        h[d:d + 4 + 8 * c] = _st.pack('<I', len(kept)) + b''.join(kept)
    _st.pack_into('<I', h, fo, f & ~0x1000)
    return bytes(h)


def _room_survivor_headers(ed, ids, eid, skip=()):
    """(survivor, new header) for surviving elements whose header parent lists name a removed room-cascade id: the list minus those ids, as
    Revit does (twin opus_delroom26: survivor 76001 loses room 303693 from its header, record unchanged). Without it the survivor-parents gate
    refuses the save (Revit would delete the survivor on load). Survivors in another partition or with an unrecognised list are refused."""
    tl = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools')
    if tl not in sys.path: sys.path.insert(0, tl)
    import rvt_survivor_parents as SP
    g = ed.g; alive = set(int(i) for i in g.e.m.ids) - set(ids)
    out = []; hits = SP.header_hits(g, sorted(ids), alive)
    for s in sorted({h[0] for h in hits} - set(skip)):
        if g.e.trace(s)[0] != g.pn: raise EditError('room %d: survivor %d that names the room in its header lives in another partition; refused, nothing changed' % (eid, s))
        if s in getattr(ed, 'ex_hdr', {}): raise EditError('room %d: survivor %d header is already being rewritten by another op of this save; refused, nothing changed' % (eid, s))
        try: T = g.template(s)
        except KeyError: raise EditError('element %d: survivor %d names a removed id in its header but has no ElemTable row, so its header cannot be rewritten here; refused, nothing changed' % (eid, s))      # c1x-rvtdel 176: Structural 2024 survivor 670565
        nh = _hdr_drop_ids(T['hdr'], T['hlog'], ids, g.W)
        if nh is None: raise EditError('room %d: survivor %d names a removed id in its header but not in a plain id list; refused, nothing changed' % (eid, s))
        out.append((s, nh)); HDR_DROPS[int(s)] = sorted(int(h[2]) for h in hits if h[0] == s)      # one entry per (list, id) occurrence
    return out


def _is_sheet(ed, eid):
    import rvt_xcache
    needles = ("'m_dbDrawingId': EID(%d)" % int(eid), "'m_ownerDBViewId': EID(%d)" % int(eid))      # Structural 2024 S000 921485 (reader class DBViewDrafting) is named only by m_ownerDBViewId of the viewports placed on it
    return any(k2[1] == 'Viewport' and any(n in str(r2.get('fields')) for n in needles) for k2, r2 in rvt_xcache.get_x(ed.src)['recs'].items())


def struct_error():
    import struct
    return struct.error
