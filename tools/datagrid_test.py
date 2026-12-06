"""Headless DataGrid test with N synthetic rows (default 20000): render, scroll, filter, sort, keyboard, selection. Prints numbers. Run with the repo venv: .venv/bin/python tools/datagrid_test.py [N]
Serves web/ from a throwaway http.server on a free port; no model needed."""
import asyncio, sys, os, json, subprocess, tempfile, time, urllib.request
sys.path.insert(0, os.path.dirname(__file__)); import cdp
D = os.path.abspath(os.path.dirname(__file__) + '/..')
N = int(sys.argv[1]) if len(sys.argv) > 1 else 20000
PAGE = """<!doctype html><meta charset=utf-8><link rel=stylesheet href=/style.css><link rel=stylesheet href=/ballet-ui.css><body style="background:#222;color:#ddd">
<script type=module>import {openGrid} from '/datagrid.js'; window.openGrid = openGrid;
const cats=['Walls','Doors','Windows','Floors','Roofs','Rooms'], lv=['Level 0','Level 1','Level 2','Level 10'];
window.mk = n => Array.from({length:n}, (_,i)=>({Mark:'M'+i, Category:cats[i%6], Level:lv[i%4], 'Type Name':'Type '+(i%97)+' '+cats[i%6], Count:String(i%500), Comments:i%7?'':'note '+i}));
window.__ready = true;</script>"""
DOCK_PAGE = """<!doctype html><meta charset=utf-8><link rel=stylesheet href=/style.css><link rel=stylesheet href=/ballet-ui.css><body>
<main><div id=side><aside id=right><div class=ptitle>Properties</div><div id=insp>props</div></aside></div>
<div id=view><canvas id=gl style="width:100%;height:100%"></canvas><div id=cmdbar class=b-cmd><input id=cmdIn><span id=cmdOut></span></div></div>
<aside id=left><div class=ptitle>Project Browser</div><nav id=tabs></nav><div id=tabbody>browser</div></aside></main>
<script type=module>import {openGrid} from '/datagrid.js'; window.openGrid = openGrid;
window.__clicks = 0; document.getElementById('gl').addEventListener('mousedown', () => __clicks++);
window.__undoLog = []; window.__undo = {push(e){ __undoLog.push(e); }};
window.rows = n => Array.from({length:n}, (_,i)=>({Name:'Row '+i, Num:String(i), Ro:'x'+i}));
window.__ready = true;</script>"""
async def dock_tests(b, port, chk):
    url = 'http://127.0.0.1:%d/d.html' % port
    await b.goto(url); await b.wait('window.__ready===true', 20); await asyncio.sleep(0.3)
    L = lambda: b.ev('JSON.stringify(__dock.layout)')
    lay = json.loads(await L())
    chk('built-ins wrapped: Properties left, Project Browser right', lay['cols']['side'][0]['p'] == ['properties'] and lay['cols']['left'][0]['p'] == ['browser'], json.dumps(lay['cols']))
    chk('built-in DOM kept (#insp, #tabbody still in the page)', await b.ev("!!document.querySelector('#insp') && !!document.querySelector('#left #tabbody') && !!document.querySelector('#pbpanel #tabs')"))
    await b.ev("openGrid({title:'GA',rows:rows(30),columns:['Name','Num'],onRun(){}});openGrid({title:'GB',rows:rows(30),columns:['Name','Num']});0")
    lay = json.loads(await L()); tiles = [(c, t['p']) for c in lay['cols'] for t in lay['cols'][c]]
    chk('two grids open as tabs of ONE new tile in the roomiest column', sum(1 for c, p in tiles if 'grid:GA' in p and 'grid:GB' in p) == 1 and len(lay['cols']['left']) == 2, json.dumps(tiles))
    # modeless: canvas click and command line still work with grids open
    r = await b.ev("(()=>{const r=document.getElementById('gl').getBoundingClientRect();return [r.left+60,r.top+60]})()"); await b.click(r[0], r[1])
    chk('modeless: canvas click reaches the viewer with grids open', await b.ev('__clicks') == 1)
    c = await b.ev("(()=>{const r=document.getElementById('cmdIn').getBoundingClientRect();return [r.left+10,r.top+8]})()"); await b.click(c[0], c[1]); await b.key('z'); await b.key('e')
    chk('modeless: command line accepts input with grids open', await b.ev("document.getElementById('cmdIn').value") == 'ze')
    await b.key('Escape'); chk('Esc in the command line does not close a grid', await b.ev("!!document.querySelector('.dgpanel')"))
    await b.ev("document.querySelector('.dgpanel:not(.dk-off) .dgq').focus();0"); await b.key('Escape')
    chk('Esc with focus in a grid closes only that grid', await b.ev("document.querySelectorAll('.dgpanel').length") == 1 and await b.ev("!__dock.has('grid:GB')"))
    await b.ev("openGrid({title:'GB',rows:rows(30),columns:['Name','Num']});0")
    # tab merge: drag the Project Browser tab (right column) into the middle of the Properties tile
    pos = lambda sel: b.ev("(()=>{const r=document.querySelector(%s).getBoundingClientRect();return [r.left+r.width/2,r.top+r.height/2,r.left,r.top,r.right,r.bottom]})()" % json.dumps(sel))
    tab = await pos('.dk-tab[data-id=browser]'); tgt = await pos('#side .dk-tile'); await b.drag(tab[0], tab[1], tgt[0], tgt[1])
    lay = json.loads(await L())
    chk('tab merge: Browser dragged onto Properties becomes a tab of its tile', lay['cols']['side'][0]['p'] == ['properties', 'browser'] and all('browser' not in t['p'] for t in lay['cols']['left']), json.dumps(lay['cols']))
    chk('tab merge: only the active tab content is shown', await b.ev("document.querySelector('#pbpanel').classList.contains('dk-off')") != await b.ev("document.querySelector('#right').classList.contains('dk-off')"))
    tab = await pos('.dk-tab[data-id=properties]'); await b.click(tab[0], tab[1]); chk('clicking a tab activates it', await b.ev("document.querySelector('#pbpanel').classList.contains('dk-off')"))
    # move between columns: grid tab from the right column to the bottom of the left column's Properties/Browser tile
    tab = await pos('.dk-tab[data-id="grid:GB"]'); tgt = await pos('#side .dk-tile'); await b.drag(tab[0], tab[1], tgt[0], tgt[5] - 6)
    lay = json.loads(await L())
    chk('move between columns: grid tab dropped on the lower edge makes a new tile in the left column', len(lay['cols']['side']) == 2 and 'grid:GB' in lay['cols']['side'][1]['p'] and [t['p'] for t in lay['cols']['left']] == [['grid:GA']], json.dumps(lay['cols']))
    # split resize
    sp = await pos('#side .dk-split'); h0 = (await pos('#side .dk-tile'))[5] - (await pos('#side .dk-tile'))[3]
    await b.drag(sp[0], sp[1], sp[0], sp[1] + 60); h1 = (await pos('#side .dk-tile'))[5] - (await pos('#side .dk-tile'))[3]
    chk('split resize: dragging the splitter by 60px grows the upper tile', 50 < h1 - h0 < 70, '%.0f -> %.0f' % (h0, h1))
    # column resize
    w0 = await b.ev("document.getElementById('side').getBoundingClientRect().width"); rz = await pos('.dk-colrz-side'); await b.drag(rz[0], rz[1], rz[0] + 40, rz[1])
    chk('column resize', 30 < await b.ev("document.getElementById('side').getBoundingClientRect().width") - w0 < 50)
    # reload: layout restored
    saved_h = json.loads(await L())['cols']['side'][0]['h']
    await b.goto(url); await b.wait('window.__ready===true', 20); await asyncio.sleep(0.3)
    lay = json.loads(await L())
    chk('layout restored after reload (tab merge + tile height + column width)', lay['cols']['side'][0]['p'] == ['properties', 'browser'] and abs((lay['cols']['side'][0]['h'] or 0) - (saved_h or 0)) < 2 and await b.ev("document.getElementById('side').getBoundingClientRect().width") > w0 + 30, json.dumps(lay['cols']) + ' w=%s' % lay['w'])
    await b.ev("openGrid({title:'GB',rows:rows(30),columns:['Name','Num']});0"); lay = json.loads(await L())
    chk('a grid re-opened after reload returns to its remembered tile', any('grid:GB' in t['p'] for t in lay['cols']['side']), json.dumps(lay['cols']))
    await b.ev("__dock.close('grid:GB');__dock.close('grid:GA');0")
    # ---- in-place editing
    await b.ev("window.__commits=[];openGrid({title:'ED',rows:rows(20),columns:[{key:'Name',edit:{type:'text',commit:async(row,v,old)=>{__commits.push([row.Num,v,old]); if(v==='bad') throw new Error('refused by test');}}},{key:'Num',edit:{type:'number',commit:async(row,v)=>{__commits.push(['num',row.Name,v])}}},'Ro'],onRun(){}});0")
    chk('editable cells are marked', await b.ev("document.querySelectorAll('.dgpanel .dgr div.ed').length") > 10 and await b.ev("!document.querySelector('.dgpanel .dgr div:nth-child(3).ed')"))
    cell = await pos('.dgpanel .dgr[data-i="2"] div:nth-child(1)'); await b.click(cell[0], cell[1]); await b.click(cell[0], cell[1], count=2)
    chk('double-click opens the cell editor', await b.ev("!!document.querySelector('.dged')"))
    await b.ev("document.querySelector('.dged').value='Renamed';0"); await b.key('Enter'); await asyncio.sleep(0.3)
    chk('Enter commits through columns[i].edit.commit', await b.ev('JSON.stringify(__commits)') == '[["2","Renamed","Row 2"]]' and await b.ev("document.querySelector('.dgpanel .dgr[data-i=\"2\"] div').textContent") == 'Renamed')
    chk('the edit registered an undo-tree step (window.__undo.push)', await b.ev('__undoLog.length') == 1 and await b.ev('__undoLog[0].label') == 'edit Name: Row 2 -> Renamed')
    await b.ev('__undoLog[0].undo()'); await asyncio.sleep(0.3)
    chk('the step carries a working inverse', await b.ev("document.querySelector('.dgpanel .dgr[data-i=\"2\"] div').textContent") == 'Row 2' and await b.ev('__commits.length') == 2)
    await b.ev("document.querySelector('.dgq').focus();0"); await b.key('ArrowDown'); await b.key('F2'); chk('F2 opens the editor on the current row', await b.ev("!!document.querySelector('.dged')"))
    await b.ev("document.querySelector('.dged').value='zzz';0"); await b.key('Escape')
    chk('Esc cancels the edit (no commit, grid stays open)', await b.ev("!document.querySelector('.dged') && __commits.length===2 && !!document.querySelector('.dgpanel')"))
    await b.key('F2'); await b.ev("document.querySelector('.dged').value='T1';0"); await b.key('Tab'); await asyncio.sleep(0.3)
    chk('Tab commits and moves to the next editable cell', await b.ev("__commits.length")==3 and await b.ev("document.querySelector('.dged') && document.querySelector('.dged').value") == await b.ev("document.querySelector('.dgpanel .dgr.cur div:nth-child(2)').textContent"))
    await b.key('Escape'); await b.ev("__dg.beginEdit(__dg.state.cur,'Name');0"); await b.ev("document.querySelector('.dged').value='bad';0"); await b.key('Enter'); await asyncio.sleep(0.3)
    chk('a refused commit keeps the editor open and shows the error', await b.ev("!!document.querySelector('.dged.bad') && /refused by test/.test(document.querySelector('.dgstat').textContent)") and await b.ev('__undoLog.length') == 2)
    await b.key('Escape'); await b.ev("__dg.close();0")
    # ---- native OS window (popup)
    await b.ev("openGrid({title:'PO',rows:rows(40),columns:['Name','Num'],onRun(){}});0")
    async def popbtn():       # a real mouse click: window.open needs a user gesture
        pb = await b.ev("[...document.querySelectorAll('.dk-tile')].find(t=>t.querySelector('.dk-tab[data-id=\"grid:PO\"]')).querySelector('.dk-pop').getBoundingClientRect().toJSON()"); await b.click(pb['x'] + pb['width'] / 2, pb['y'] + pb['height'] / 2)
    await popbtn()
    ok = True
    try: await b.wait("__dock.state('grid:PO')==='pop' && __dock.panels.get('grid:PO').attached", 15)
    except Exception: ok = False
    targets = json.load(urllib.request.urlopen('http://127.0.0.1:%d/json' % b.port)); pages = [t for t in targets if t['type'] == 'page']
    chk('pop out: a second native window (extra page target) opens, titled "rvt-ballet - PO"', ok and len(pages) >= 2 and any(t['title'] == 'rvt-ballet - PO' for t in pages), json.dumps([t['title'] for t in pages]))
    if ok:
        chk('pop out: the panel element lives in the popup document and still works (filter in the popup)', await b.ev("(()=>{const w=__dock.panels.get('grid:PO').win;const q=w.document.querySelector('.dgq');q.value='Row 3';q.dispatchEvent(new Event('input'));return w.document.querySelector('.dgcount').textContent})()") == '13 / 40')
        await b.ev("__dock.panels.get('grid:PO').win.document.querySelector('.dk-dockb').click();0"); await asyncio.sleep(0.5)
        chk('pop out: the popup Dock button re-docks the panel in the main window', await b.ev("__dock.state('grid:PO')") == 'dock' and await b.ev("!!document.querySelector('.dk-tile .dgpanel')"))
        await popbtn(); await b.wait("__dock.state('grid:PO')==='pop' && __dock.panels.get('grid:PO').attached", 10)
        await b.ev("__dock.panels.get('grid:PO').win.close();0"); await asyncio.sleep(1)
        chk('pop out: closing the popup window re-docks the panel', await b.ev("__dock.state('grid:PO')") == 'dock')
    await b.ev("__dock.floatIt('grid:PO');0"); chk('in-page float fallback (popup blocked) works', await b.ev("__dock.state('grid:PO')==='float' && !!document.querySelector('.dk-float .dgpanel')"))
    fb = await pos('.dk-dockb'); await b.click(fb[0], fb[1]); chk('float Dock button re-docks', await b.ev("__dock.state('grid:PO')") == 'dock')
async def main():
    d = tempfile.mkdtemp(); open(d + '/t.html', 'w').write(PAGE); open(d + '/d.html', 'w').write(DOCK_PAGE); port = 9100 + os.getpid() % 300
    # serve web/ plus t.html: copy symlinks
    for f in os.listdir(D + '/web'): os.symlink(D + '/web/' + f, d + '/' + f)
    srv = subprocess.Popen([sys.executable, '-m', 'http.server', str(port), '-b', '127.0.0.1', '-d', d], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    b = cdp.Browser(size=(1200, 800)); fails = []
    def chk(name, ok, extra=''):
        print(('PASS ' if ok else 'FAIL ') + name, extra); (None if ok else fails.append(name))
    try:
        cdp.wait_http('http://127.0.0.1:%d/t.html' % port, 20); await b.start(); await b.goto('http://127.0.0.1:%d/t.html' % port); await b.wait('window.__ready===true', 30)
        await b.ev("window.__errs=[];addEventListener('error',e=>__errs.push(String(e.message)));0")
        t = await b.ev("(()=>{const rows=mk(%d);const t0=performance.now();window.__ran=null;openGrid({title:'T',rows,columns:['Mark','Category','Level','Type Name','Count','Comments'],onRun:(r,i)=>{window.__ran=[r.length,i[0]]}});return performance.now()-t0})()" % N)
        chk('open %d rows' % N, t < 1500, '%.0f ms' % t)
        n = await b.ev("document.querySelectorAll('.dgpanel .dgr').length"); chk('virtualised (rendered rows << total)', 0 < n < 120, '%d DOM rows' % n)
        chk('count label', await b.ev("document.querySelector('.dgcount').textContent") == '%d / %d' % (N, N))
        t = await b.ev("(()=>{const s=document.querySelector('.dgscroll');const t0=performance.now();for(let i=0;i<200;i++){s.scrollTop=i*5000%(s.scrollHeight-s.clientHeight);s.dispatchEvent(new Event('scroll'))}return (performance.now()-t0)/200})()")
        chk('scroll 200 jumps', t < 8, '%.2f ms/jump' % t)
        t = await b.ev("(()=>{const q=document.querySelector('.dgq');const t0=performance.now();q.value='doors //level 1';q.dispatchEvent(new Event('input'));return performance.now()-t0})()")
        c = await b.ev("document.querySelector('.dgcount').textContent"); chk('filter "doors //level 1" (substring: Level 1 and Level 10)', t < 400 and c.split(' / ')[0] == str(sum(1 for i in range(N) if i % 6 == 1)), '%.0f ms, %s' % (t, c))
        t = await b.ev("(()=>{const q=document.querySelector('.dgq');const t0=performance.now();q.value='/s count desc';q.dispatchEvent(new Event('input'));return performance.now()-t0})()")
        top = await b.ev("document.querySelector('.dgr div:nth-child(5)').textContent"); chk('query sort /s count desc', top == '499' and t < 1500, '%.0f ms, top=%s' % (t, top))
        await b.ev("(()=>{const q=document.querySelector('.dgq');q.value='';q.dispatchEvent(new Event('input'))})()")
        t = await b.ev("(()=>{const t0=performance.now();document.querySelectorAll('.dgh')[4].click();return performance.now()-t0})()")
        top = await b.ev("document.querySelector('.dgr div:nth-child(5)').textContent"); chk('header click sorts by Count asc', top == '0' and t < 1500, '%.0f ms' % t)
        await b.ev("(()=>{const q=document.querySelector('.dgq');q.value='/ft mark /at count';q.dispatchEvent(new Event('input'))})()")
        chk('/ft mark /at count -> 2 columns', await b.ev("document.querySelectorAll('.dgh').length") == 2)
        await b.ev("(()=>{const q=document.querySelector('.dgq');q.value='M12';q.dispatchEvent(new Event('input'))})()")
        await b.key('ArrowDown'); await b.key('Enter'); await asyncio.sleep(0.2)
        r = await b.ev('JSON.stringify(window.__ran)'); chk('ArrowDown+Enter runs 2nd row', r != 'null' and json.loads(r)[0] == 1, r)
        chk('panel stays open after run (modeless)', await b.ev("!!document.querySelector('.dgpanel')")); await b.key('Escape')
        await b.ev("openGrid({title:'T',rows:mk(50),columns:['Mark'],onRun:(r)=>{window.__ran=r.length}});0"); await b.key('Escape')
        chk('Esc closes the focused panel', await b.ev("!document.querySelector('.dgpanel')"))
        await b.ev("window.__ran=null;openGrid({title:'T',rows:mk(50),columns:['Mark'],onRun:(r)=>{window.__ran=r.length}});0")
        await b.ev("document.querySelector('.dgq').dispatchEvent(new KeyboardEvent('keydown',{key:'a',ctrlKey:true,bubbles:true}));0"); await b.key('Enter'); await asyncio.sleep(0.2)
        chk('Ctrl+A then Enter runs all 50', await b.ev('window.__ran') == 50); await b.ev('__dg.close();0')
        await b.ev("openGrid({title:'RZ',rows:mk(40),columns:['Mark','Category'],onRun(){}});0")
        x = await b.ev("(()=>{const r=document.querySelector('.dgrz').getBoundingClientRect();return [r.left+3,r.top+5]})()")
        await b.drag(x[0], x[1], x[0] + 60, x[1]); w = await b.ev("document.querySelector('.dgh').getBoundingClientRect().width"); chk('column resize by drag', w > 190, '%.0f px' % w)
        await b.ev("__dg.close();openGrid({title:'RZ',rows:mk(40),columns:['Mark','Category'],onRun(){}});0")
        w2 = await b.ev("document.querySelector('.dgh').getBoundingClientRect().width"); chk('column width persisted', abs(w2 - w) < 1, '%.0f px' % w2)
        errs = await b.ev('JSON.stringify(__errs)'); chk('no js errors', errs == '[]', errs)
        await b.ev("openGrid({title:'T',rows:mk(300),columns:['Mark','Category','Level'],onRun(){}});0"); await asyncio.sleep(0.4); await b.shot(tempfile.gettempdir() + '/dg.png'); await b.ev("__dg.close();0")
        await dock_tests(b, port, chk)
    finally:
        await b.close(); srv.terminate()
    print('FAILED: ' + ', '.join(fails) if fails else 'ALL PASS'); sys.exit(1 if fails else 0)
asyncio.run(main())
