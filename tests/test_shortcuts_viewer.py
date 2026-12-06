"""headless test of the class A Revit shortcuts (web/shortcuts-viewer.js): type the letters, assert the viewer state changes.
usage: tests/test_shortcuts_viewer.py [MODELDIR] [port]   (exit 0 = ok). Uses an Autodesk sample from the cache; headless chromium only."""
import asyncio, sys, os, subprocess, glob, socket
D = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, D + '/tools'); import cdp
def free():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p
async def main(d, port):
    srv = subprocess.Popen([D + '/rvt-ballet', 'serve', d, '--port', str(port)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    cdp.wait_http('http://127.0.0.1:%d/api/models' % port); b = cdp.Browser(port=free(), size=(1200, 800)); await b.start(); bad = []
    async def typ(s):      # ui-199 command entry: letters go to the command line, Space runs the terminated word as a Revit shortcut
        for c in s: await b.key(c.lower())
        await b.key(' '); await asyncio.sleep(0.5)
    async def chk(name, js, want=True):
        v = await b.ev(js)
        if bool(v) != want: bad.append('%s: %r' % (name, v))
    try:
        await b.goto('http://127.0.0.1:%d/' % port); await b.wait('window.__loaded===true', 120)
        await b.ev("window.__rbCmd('fit')"); await asyncio.sleep(0.5)
        dist = "__camera.position.distanceTo(__controls.target)"
        d0 = await b.ev(dist)
        await typ('ZO'); d1 = await b.ev(dist)
        if abs(d1 / d0 - 2) > 0.01: bad.append('ZO distance ratio %s' % (d1 / d0))
        await typ('ZP'); d2 = await b.ev(dist)
        if abs(d2 / d0 - 1) > 0.01: bad.append('ZP did not restore %s' % (d2 / d0))
        await typ('ZR'); d3 = await b.ev(dist)
        if abs(d3 / d0 - 0.5) > 0.01: bad.append('ZR ratio %s' % (d3 / d0))
        await typ('ZV'); await typ('ZZ'); await chk('ZV then ZZ back', "Math.abs(%s/%f-1)<0.01" % (dist, d3))
        # category: select all walls, HC hides the category, RH reveals then restores, IC isolates
        await b.ev("window.__rbCmd('select //category Walls')"); await asyncio.sleep(0.3)
        await chk('walls selected', "S.sel.size>0")
        await typ('HC'); await chk('HC hides Walls', "S.catHidden.has('Walls')")
        await typ('RH'); await chk('RH reveals', "S.catHidden.size===0")
        await typ('RH'); await chk('RH restores', "S.catHidden.has('Walls')")
        await b.ev("S.catHidden.clear(); window.__rbCmd('select //category Walls')"); await asyncio.sleep(0.3)
        await typ('IC'); await chk('IC isolates Walls', "!S.catHidden.has('Walls') && S.catHidden.size===S.byCat.size-1")
        await b.ev("S.catHidden.clear(); window.__rbCmd('select //category Walls')"); await asyncio.sleep(0.3)
        await typ('VH'); await chk('VH hides Walls', "S.catHidden.has('Walls')")
        await b.ev("S.catHidden.clear(); refreshState()")
        await b.ev("document.querySelector('#left').hidden=true")
        await typ('VG'); await chk('VG shows project browser', "!document.querySelector('#left').hidden && S.tab==='tree'")
        await b.ev("document.querySelector('#left').hidden=true"); await typ('VV'); await chk('VV', "!document.querySelector('#left').hidden")
        await typ('TW'); await chk('TW next tab', "S.tab==='levels'")
        bg0 = await b.ev("__scene.background.getHex()"); await typ('CA'); bg1 = await b.ev("__scene.background.getHex()")
        if bg1 == bg0: bad.append('CA did not change the canvas colour')
        await typ('CA'); await chk('CA toggles back', "__scene.background.getHex()===%d" % bg0)
        await typ('3O'); await chk('3O orbit', "document.querySelector('#navSel').value==='orbit'")
        await typ('32'); await chk('32 revit', "document.querySelector('#navSel').value==='revit'")
        await b.ev("window.__rbCmd('select //category Walls')"); await asyncio.sleep(0.3); await typ('BX'); await asyncio.sleep(0.5)
        exp = await b.ev("""(async()=>{const bx=new THREE.Box3();for(const i of S.sel){const q=await bbOf(i);if(q)bx.union(q)}bx.expandByScalar(.3);const mb=modelBox(),o={};
          for(const k of ['x','y','z']){const w=(mb.max[k]-mb.min[k])||1;o[k]=[Math.max(0,Math.round((bx.min[k]-mb.min[k])/w*1000)),Math.min(1000,Math.round((bx.max[k]-mb.min[k])/w*1000))]}return o})()""")
        got = await b.ev("(()=>{const o={};for(const k of ['x','y','z'])o[k]=[+document.querySelector('#bx'+k+'0').value,+document.querySelector('#bx'+k+'1').value];return o})()")
        await chk('BX switched to box mode', "document.querySelector('#secMode').value==='box'")
        if got != exp: bad.append('BX slider values %s expected %s' % (got, exp))
        await b.ev("document.querySelector('#bShowAll').click()"); await asyncio.sleep(0.3)
        # ZS with a stub sheets page (same origin srcdoc iframe defining fit())
        await b.ev("(()=>{const f=document.querySelector('#shFrame');f.srcdoc='<script>window.fitted=0;function fit(){window.fitted++}<\\/script><svg><path d=\"M0 0L9 9\" style=\"stroke-width:5\"/></svg>';document.querySelector('#sheetspane').hidden=false;S.sheetsOpen=true})()"); await asyncio.sleep(0.8)
        await typ('ZS'); await chk('ZS calls the sheets page fit()', "document.querySelector('#shFrame').contentWindow.fitted===1")
        tl = "getComputedStyle(document.querySelector('#shFrame').contentDocument.querySelector('path')).strokeWidth"
        w0 = await b.ev(tl); await typ('TL'); w1 = await b.ev(tl); await typ('TL'); w2 = await b.ev(tl)
        if not (w0 != '1px' and w1 == '1px' and w2 == w0): bad.append('TL stroke widths %s %s %s' % (w0, w1, w2))
        await b.ev("S.sheetsOpen=false;document.querySelector('#sheetspane').hidden=true")
        # EOH / VOH halftone: ghost bit (8) in the state texture
        fl = "(i=>__U.tState.value.image.data[i*4]&8)"
        await b.ev("document.querySelector('#bShowAll').click(); window.__rbCmd('select //category Walls')"); await asyncio.sleep(0.5)
        i0 = await b.ev("[...S.sel][0]")
        await typ('EOH'); await chk('EOH ghosts the selection', "%s(%d)===8" % (fl, i0))
        await typ('EOH'); await chk('EOH again removes it', "%s(%d)===0" % (fl, i0))
        await b.ev("S.sel.clear(); window.__rbCmd('select //category Walls')"); await asyncio.sleep(0.4)
        await typ('VOH'); await chk('VOH ghosts the whole category', "S.byCat.get('Walls').every(i=>(__U.tState.value.image.data[i*4]&8)===8) && S.half.size===S.byCat.get('Walls').length")
        await b.ev("document.querySelector('#bShowAll').click()"); await chk('SHOWALL clears halftone', "S.half.size===0")
        # EOD override colour: texture entry set for the selection (and not for others), cycles, then removed
        await b.ev("document.querySelector('#bShowAll').click(); window.__rbCmd('select //category Walls')"); await asyncio.sleep(0.5)
        cd = "S.colData[%d*4+3]"; cr = "S.colData[%d*4]"
        await typ('EOD'); await chk('EOD sets red', "%s===255 && %s===230" % (cd % i0, cr % i0))
        await chk('EOD leaves other categories alone', "!(S.byCat.get([...S.byCat.keys()].find(c=>c!=='Walls')).some(i=>S.colData[i*4+3]))")
        await typ('EOD'); await chk('EOD next colour', "%s===40" % (cr % i0))
        for _ in range(4): await typ('EOD')
        await chk('EOD removes after the last colour', "%s===0" % (cd % i0))
        await typ('EOD'); await b.ev("document.querySelector('#bShowAll').click()"); await chk('SHOWALL clears colours', "S.colData.every(v=>v===0)")
        # VR read-only view range dialog from a fake open plan view
        await b.ev("S.openView={kind:'Plan',name:'L1',cut:{origin:[0,0,3.2]},range:{bottom:0.5,top:4.1}}"); await typ('VR')
        await chk('VR shows cut plane and range', "(t=>t.includes('3.200 m')&&t.includes('0.500 m')&&t.includes('4.100 m'))(document.querySelector('#kdlg').textContent)")
        await b.key('Escape'); await b.ev("S.openView=null"); await typ('VR'); await chk('VR without a plan view explains', "document.querySelector('#kdlg').textContent.includes('Open a plan view')"); await b.key('Escape')
        # XS / XL / VF selection filters
        await b.ev("localStorage.clear(); document.querySelector('#bShowAll').click(); window.__rbCmd('select //category Walls')"); await asyncio.sleep(0.5)
        nw = await b.ev("S.sel.size"); await typ('XS')
        await b.ev("S.sel=new Set(); refreshState()"); await typ('XL'); await chk('XL lists the saved filter', "document.querySelector('#kdlg').textContent.includes('Filter 1')")
        await b.ev("document.querySelector('#kdlg .fsel').click()"); await chk('retrieve re-selects the same elements', "S.sel.size===%d" % nw)
        await typ('VF'); await b.ev("document.querySelector('#kdlg .fdel').click()"); await chk('delete removes the filter', "!document.querySelector('#kdlg').textContent.includes('Filter 1')"); await b.key('Escape')
        # GD dialog toggles the existing display buttons
        sh0 = await b.ev("document.querySelector('#bShadow').classList.contains('on')"); await typ('GD')
        await chk('GD lists the shadow row', "document.querySelector('#kdlg').textContent.includes('Sun shadows')")
        await b.ev("document.querySelector('#kdlg .gdt').click()"); await chk('GD toggle flips Shadows', "document.querySelector('#bShadow').classList.contains('on')===%s" % ('false' if sh0 else 'true'))
        await chk('GD dialog shows the new state', "document.querySelector('#kdlg .gdt').textContent===%s" % ("'off'" if sh0 else "'on'"))
        await b.ev("document.querySelector('#kdlg .gdt').click()"); await b.key('Escape')
        # 3W walk: ArrowUp moves the camera forward on the ground plane (y unchanged); 3F fly: PageUp raises it; Escape leaves
        await typ('3W'); p0 = await b.ev("__camera.position.toArray()"); await b.key('ArrowUp'); p1 = await b.ev("__camera.position.toArray()")
        if sum((x - y) ** 2 for x, y in zip(p0, p1)) < 1e-6 or abs(p0[1] - p1[1]) > 1e-6: bad.append('3W ArrowUp %s -> %s' % (p0, p1))
        await b.key('Escape'); await b.key('ArrowUp'); p2 = await b.ev("__camera.position.toArray()")
        if p2 != p1: bad.append('arrow still moves after Escape')
        await typ('3F'); await b.key('PageUp'); p3 = await b.ev("__camera.position.toArray()")
        if p3[1] - p2[1] < 1e-3: bad.append('3F PageUp did not raise %s -> %s' % (p2, p3))
        await b.key('Escape')
        # snap overrides: measure mode on, pick an element, ask snapTo directly in each mode
        await typ('DI'); await asyncio.sleep(0.3)
        await b.ev("window.__rbCmd('fit')"); await asyncio.sleep(1)
        pk = await b.ev("""(()=>{const r=document.querySelector('#gl').getBoundingClientRect();for(let y=r.top+r.height*.3;y<r.bottom-r.height*.3;y+=r.height/12)for(let x=r.left+r.width*.3;x<r.right-r.width*.3;x+=r.width/12){const h=__pickAt(x,y);if(h&&h.p)return h}return null})()""")
        if not pk: bad.append('no pick for snap test')
        else:
            for k, kind in (('SE', 'vertex'), ('SM', 'midpoint'), ('SN', 'edge'), ('SC', 'center')):
                await typ(k); got = await b.ev("(()=>{const r=snapTo(%d,new THREE.Vector3(%s),50);return r&&r.kind})()" % (pk['id'], ','.join(map(str, pk['p']))))
                if got != kind: bad.append('%s snap kind %r want %s' % (k, got, kind))
            await typ('SP'); P = ','.join(map(str, pk['p']))
            await b.ev("S.mpts=[]"); k0 = await b.ev("snapTo(%d,new THREE.Vector3(%s),50).kind" % (pk['id'], P))
            if k0 != 'edge': bad.append('SP without a first point should fall back to nearest edge, got %r' % k0)
            await b.ev("S.mpts=[new THREE.Vector3(%s).add(new THREE.Vector3(3,2,1))]" % P)
            r = await b.ev("""(()=>{const ref=S.mpts[0],r=snapTo(@ID,new THREE.Vector3(@P),50);if(!r)return null;const v=r.pt.clone().sub(ref);
              let ok=false;for(const m of S.elRanges.get(@ID)){const pos=m.mesh.geometry.attributes.position,ix=m.mesh.geometry.index;for(let k=m.start;k<m.start+m.count&&!ok;k++){const q=[0,1,2].map(j=>new THREE.Vector3().fromBufferAttribute(pos,ix.getX(3*k+j)));
              for(let j=0;j<3;j++){const u=q[j],w=q[(j+1)%3],e=w.clone().sub(u);if(e.length()<1e-6)continue;const f=r.pt.clone().sub(u);const dist=f.clone().sub(e.clone().multiplyScalar(f.dot(e)/e.lengthSq())).length();
              if(dist<1e-4&&f.dot(e)/e.lengthSq()>-1e-6&&f.dot(e)/e.lengthSq()<1+1e-6&&Math.abs(v.dot(e.clone().normalize()))<1e-3*Math.max(1,v.length())){ok=true;break}}}}return {kind:r.kind,ok}})()""".replace('@ID', str(pk['id'])).replace('@P', P))
            if not r or r['kind'] != 'perpendicular' or not r['ok']: bad.append('SP result %r (want a perpendicular foot lying on an edge)' % r)
            await b.ev("S.mpts=[]")
            await typ('SO'); await chk('SO sets none', "__snapMode==='none'"); await typ('SS'); await chk('SS sets all', "__snapMode==='all'")
        # S2: two canvas clicks -> one measure point at the midpoint of the two picks
        await typ('SO'); await b.ev("S.mpts=[]"); await typ('S2')
        pts = await b.ev("""(()=>{const r=document.querySelector('#gl').getBoundingClientRect(),o=[];for(let y=r.top+r.height*.3;y<r.bottom-r.height*.3&&o.length<2;y+=r.height/10)for(let x=r.left+r.width*.3;x<r.right-r.width*.3&&o.length<2;x+=r.width/10){const h=__pickAt(x,y);if(h&&h.p&&!o.some(q=>Math.hypot(q.x-x,q.y-y)<60))o.push({x,y,p:h.p})}return o})()""")
        if len(pts) < 2: bad.append('S2: no two pick points')
        else:
            for q in pts: await b.click(q['x'], q['y']); await asyncio.sleep(0.5)
            m = await b.ev("S.mpts.length?S.mpts[0].toArray():null"); exp = [(u + v) / 2 for u, v in zip(pts[0]['p'], pts[1]['p'])]
            if not m or max(abs(u - v) for u, v in zip(m, exp)) > 1e-3: bad.append('S2 midpoint %s expected %s' % (m, exp))
            await chk('S2 consumed (disarmed)', "window.__snapS2===null")
        await typ('SS'); await typ('DI')
        # classification messages
        await typ('WA'); await chk('C message', "document.querySelector('#kdlg').textContent.includes('not available in the viewer')")
        await b.key('Escape'); await typ('AV'); await chk('B message', "document.querySelector('#kdlg').textContent.includes('Viewer feature missing')")
        await b.key('Escape')
        errs = [l for l in b.logs if l.startswith('EXC') or l.lower().startswith('error')]; bad += ['console: ' + e[:200] for e in errs]
    finally: await b.close(); srv.terminate()
    print('SHORTCUTS FAIL: ' + '; '.join(bad) if bad else 'SHORTCUTS OK'); sys.exit(1 if bad else 0)
m = sys.argv[1] if len(sys.argv) > 1 else sorted(x for x in glob.glob(os.path.expanduser('~/.cache/rvt-ballet/models/*rst_basic*/')) if not x.rstrip('/').endswith('.tmp'))[0]
asyncio.run(main(m, int(sys.argv[2]) if len(sys.argv) > 2 else free()))
