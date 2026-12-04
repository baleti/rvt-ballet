"""set_text (text note content) is NOT in the 2020-2023 op sets: on the Autodesk rst_basic sample of 2021, 2022, 2023 (YEARS env) an in-place save of a set_text edit is refused (EditError when the op is disabled, UnsupportedVersion when RVTBALLET_ENABLE_TEXTCONTENT=1 opts the op in), the file stays byte-identical, no stray files. Offline, <3 GB. python tests/test_pre2024_set_text_refused.py"""
import os, sys, shutil, tempfile, json, hashlib, subprocess, glob
HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, HERE); sys.path.insert(0, os.path.expanduser('~/src/savegate'))
BIN = os.path.join(HERE, 'bin', 'rvt-ballet'); fails = []
for Y in os.environ.get('YEARS', '2021,2022,2023').split(','):
    S = (sorted(glob.glob(os.path.expanduser('~/rvtfix/corpus/%s/*rst_basic*.rvt' % Y))) or [None])[0]
    if not S: print(Y, 'sample absent: skipped'); continue
    tsv = subprocess.run([BIN, 'query', 'elements', '--tsv', S], capture_output=True, text=True, timeout=900).stdout
    EIDS = [int(l.split('\t')[0]) for l in tsv.splitlines() if l.split('\t')[1:2] == ['TextNote']][:15]
    for opt in (False, True):
        code = ("import os,sys,shutil,tempfile,json,hashlib\nsys.path.insert(0,%r);sys.path.insert(0,%r)\nY=%r;T=tempfile.mkdtemp();json.dump({'rvt':{Y:'open'}},open(T+'/gate.json','w'))\n"
                "os.environ.update(SAVEGATE_JOURNAL=T+'/j',SAVEGATE_CACHE=T+'/c',RVTBALLET_EDIT_BACKEND='rvtedit',RVTBALLET_ALLOW_OVERWRITE='1',SAVEGATE_GATE=T+'/gate.json')\n"
                "from rvtballet import save\nsave._import();import savegate as sg\nP=T+'/m.rvt';shutil.copy(%r,P);h=hashlib.sha256(open(P,'rb').read()).hexdigest()\n"
                "ss=save.SaveSessions(sg.Config(allow_overwrite=True,require_gate=False));ss.doc('m',P)\nr='SAVED'\n"
                "for E in %r:\n try:\n  save.add_edit(ss,'m',P,{'op':'set_text','eid':E,'value':'new text'});save.save_overwrite(ss,'m',P);break\n except Exception as e:\n  r=type(e).__name__\n  if r!='EditError' or not os.environ.get('RVTBALLET_ENABLE_TEXTCONTENT'): break\n"
                "print(r,hashlib.sha256(open(P,'rb').read()).hexdigest()==h,sorted(os.listdir(T)));shutil.rmtree(T,ignore_errors=True)\n") % (HERE, os.path.expanduser('~/src/savegate'), Y, S, EIDS)
        env = dict(os.environ, RVTPLAT_MEM_GB='4'); env.pop('RVTBALLET_ENABLE_TEXTCONTENT', None)
        if opt: env['RVTBALLET_ENABLE_TEXTCONTENT'] = '1'
        r = subprocess.run([sys.executable, '-c', code], capture_output=True, text=True, env=env, timeout=900); out = r.stdout.strip().splitlines()[-1] if r.stdout.strip() else r.stderr[-200:]
        want = 'UnsupportedVersion' if opt else 'EditError'; ok = out.startswith(want + ' True') and "'j'" in out and "'m.rvt'" in out and 'tmp' not in out
        print(Y, 'opt-in' if opt else 'default', out[:120], 'OK' if ok else 'FAIL')
        if not ok: fails.append((Y, opt))
assert not fails, fails
print('pre-2024 set_text refused ok')
