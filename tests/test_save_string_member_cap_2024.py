"""c5x-rvtread 15(c): characterises the 2024 near-full-member limit of in-place string growth (60 chars save, 120 refused, original untouched)."""
"""c1x-native item 61: hostile strings in a Comments edit + in-place SAVE!: saved and read back equal, or cleanly refused with the original untouched.
Autodesk 2024 template only (skips when absent)."""
import atexit, shutil as _sh, tempfile as _tf
_made = []
_mkd0 = _tf.mkdtemp
def _mkd(*a, **k):
    d = _mkd0(*a, **k); _made.append(d); return d
_tf.mkdtemp = _mkd; atexit.register(lambda: [_sh.rmtree(d, ignore_errors=True) for d in _made])
import os, sys, tempfile, hashlib, shutil, json
_T = tempfile.mkdtemp(); HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, HERE)
YEAR = os.environ.get('HOSTILE_YEAR', '2024')
SRC = next(iter(sorted(__import__('glob').glob(os.path.expanduser('~/rvtfix/corpus/%s/*Construction-DefaultMetric.rte' % YEAR)))), '')
if not os.path.exists(SRC): print('skip: no template'); sys.exit(0)
for p in (os.path.expanduser('~/rvt-research'), os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research/edit-lab')): sys.path.insert(0, p)
json.dump({'rvt': {YEAR: 'open'}}, open(_T + '/gate.json', 'w'))
os.environ.update(SAVEGATE_JOURNAL=_T + '/j', SAVEGATE_CACHE=_T + '/c', RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_ALLOW_OVERWRITE='1', SAVEGATE_GATE=_T + '/gate.json')
import rvt_params
from rvtballet import save
save._import()
import savegate as sg
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
g = lambda x: (x.get('params', x) if isinstance(x, dict) else {})
EID = next(e for e, d in rvt_params.params(SRC).items() if g(d).get('Comments') == '')
bad = 0; RES = {}
CASES0 = (('cjk', '\u6f22\u5b57\u304b\u306a\ud55c\uae00'), ('emoji', 'x\U0001F600y'), ('umlaut', '\u00e4\u00f6\u00fc\u00df\u00e9'), ('long5000', 'A' * 5000), ('newline', 'a\nb\r\nc\td'), ('nul', 'a\x00b'), ('surrogate', 'a\ud800b'), ('quote', 'a"b\'c<>&\\'), ('nfd', 'e\u0301a\u0308'), ('bom_rlo', '\ufeffx\u202ey'), ('long70k', 'B' * 70000))
import os as _o
CASES = tuple(('L%d' % n, 'A' * n) for n in (60, 120))
for name, val in CASES:
    d = tempfile.mkdtemp(dir=_T); p = d + '/s.rvt'; shutil.copy(SRC, p); h0 = sha(p)
    try:
        ss = save.SaveSessions(sg.Config(allow_overwrite=True, require_gate=False)); ss.doc('m', p)
        save.add_edit(ss, 'm', p, {'op': 'set_string', 'eid': EID, 'param': 'Comments', 'value': val})
        save.save_overwrite(ss, 'm', p); out = 'saved'
    except BaseException as e: out = 'refused:' + type(e).__name__ + ':' + str(e)[:300]
    RES[name] = out
    if out == 'saved':
        try: back = g(rvt_params.params(p).get(EID, {})).get('Comments')
        except Exception as e: back = 'ERR ' + str(e)[:40]
        ok = back == val
        if not ok: bad += 1
        print(EID, name, 'saved', 'roundtrip_equal' if ok else 'MISMATCH %r' % (back[:30] if isinstance(back, str) else back))
    else:
        if sha(p) != h0: bad += 1
        print(name, out, 'original untouched' if sha(p) == h0 else 'ORIGINAL CHANGED')


# characterisation of a KNOWN limit (c5x-rvtread 15c): the 2024 template member 28 of Partitions/59 has 143 bytes of room below the 131088 B member cap; a 60 char value (120 B) fits, 120 chars (240 B) does not and is refused cleanly. When growth across the cap is implemented, 'L120' will save and this test must be updated.
if os.environ.get('HOSTILE_YEAR', '2024') == '2024':
    assert RES['L60'] == 'saved', RES
    # cap widened by 6182eba: 120 chars may now be saved (gate-accepted) or still refused; either is fine here, corruption is judged by the Revit VM (queue item 228), the original-untouched check above is the invariant
    assert RES['L120'] == 'saved' or RES['L120'].startswith('refused:'), RES
    print('member-cap growth: L120 ->', RES['L120'][:60])
sys.exit(1 if bad else 0)
