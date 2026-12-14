"""Installed Chromium smoke of exact built Gateway. Disposable profile, synthetic network only."""
import json
import hashlib
import copy
import sys
import tempfile
import zipfile
from pathlib import Path
from playwright.sync_api import sync_playwright,expect

archive=Path(sys.argv[1]).resolve()
evidence=Path(sys.argv[2]).resolve()
evidence.mkdir(parents=True,exist_ok=True)
projects=['autoLoop','demo-A','demo-B']
q={'schema':2,'epoch':'al514-batch-2','revision':3,'stopGeneration':0,'stopped':False,'projects':[{'id':p,'pauseGeneration':0,'paused':False,'rounds':[{'round':n,'state':'READY' if n==1 else 'WAITING','claim':None,'result':None,'receipt':None} for n in (1,2,3)]} for p in projects]}
legacy={'state':'BLOCKED_DRAFT','reservedAt':123,'runId':46977319228,'url':'https://chatgpt.com/c/synthetic-test'}
with tempfile.TemporaryDirectory() as temp,sync_playwright() as pw:
    root=Path(temp)/'extension';root.mkdir()
    with zipfile.ZipFile(archive) as z:
        for member in z.namelist():
            assert (root/member).resolve().is_relative_to(root.resolve())
        z.extractall(root)
    profile=Path(temp)/'profile'
    def launch(live=False):
        resolver='--host-resolver-rules=MAP chatgpt.com ~NOTFOUND' if live else '--host-resolver-rules=MAP api.github.com ~NOTFOUND, MAP chatgpt.com ~NOTFOUND'
        ctx=pw.chromium.launch_persistent_context(str(Path(temp)/'live-profile' if live else profile),channel='chromium',headless=True,viewport={'width':400,'height':600},ignore_default_args=['--disable-extensions'],args=['--no-sandbox','--disable-background-networking',resolver,f'--disable-extensions-except={root}',f'--load-extension={root}'])
        ctx.set_default_timeout(15000)
        sw=ctx.service_workers[0] if ctx.service_workers else ctx.wait_for_event('serviceworker',timeout=20000)
        base=sw.url.rsplit('/',1)[0]
        page=ctx.new_page()
        page.goto(base+'/popup.html')
        expect(page.locator('#offline')).to_be_enabled(timeout=20000)
        return ctx,sw,page,base
    def req(page,typ,**kw):
        return page.evaluate("async m=>chrome.runtime.sendMessage({version:'0.5.0',...m})",{'type':typ,**kw})
    def alarm(sw):return sw.evaluate("chrome.alarms.get('ap040_queue_poll')")
    ctx,sw,page,base=launch()
    try:
        assert sw.evaluate("chrome.runtime.getManifest().version")=='0.5.0'
        sw.evaluate('(s)=>chrome.storage.local.set({oneShotUiSmoke01:s})',legacy)
        fixture=ctx.new_page();fixture.goto(base+'/fixture.html');fixture.locator('#run').click()
        expect(fixture.locator('#summary')).to_contain_text('12/12 PASS',timeout=15000)
        assert len(json.loads(fixture.locator('#report').text_content()))==12
        print('PASS installed extension and 12/12 DOM fixture',flush=True)
        sw.evaluate("""q=>{globalThis.__smokeReads=0;globalThis.fetch=async (url,options)=>{if(!url.includes('/contents/cloud-batch.json?ref=smoke/al-514-batch-2')||options.credentials!=='omit'||options.method)throw Error('UNEXPECTED_NETWORK');globalThis.__smokeReads++;return new Response(JSON.stringify({encoding:'base64',sha:'a'.repeat(40),content:btoa(JSON.stringify(q))}),{status:200});}}""",q)
        assert req(page,'MONITOR_SOURCE',source='ALBATCH')['ok']
        r=req(page,'MONITOR_ON',consent=True)
        assert r['ok'] and r['monitor']['fresh'] and r['monitor']['revision']==3,r
        assert [p['alias'] for p in r['monitor']['projects']]==projects
        assert all(p['state']=='READY' for p in r['monitor']['projects'])
        assert sw.evaluate('globalThis.__smokeReads')==1
        assert req(page,'MONITOR_REFRESH')['ok']
        assert sw.evaluate('globalThis.__smokeReads')==1
        a=alarm(sw);assert a and 'periodInMinutes' not in a,a
        assert abs(a['scheduledTime']-r['monitor']['nextAt'])<1000
        print('PASS real Chromium worker, three-project monitor, one-shot alarm, no early GET',flush=True)
        # Reopen actual popup page to read persisted status rather than rely on a UI polling race.
        page.reload();expect(page.locator('#queueProjects')).to_contain_text('demo-B')
        expect(page.locator('#cancel')).to_be_in_viewport(ratio=1)
        expect(page.locator('#queueProjects')).to_contain_text('Готов к выполнению')
        page.locator('#diagnostics').scroll_into_view_if_needed()
        expect(page.locator('#cancel')).to_be_in_viewport(ratio=1)
        page.screenshot(path=str(evidence/'sticky-stop.png'))
        page.locator('header').scroll_into_view_if_needed()
        page.screenshot(path=str(evidence/'monitor.png'),full_page=True)
        print('PASS STOP remains visible at 400x600 viewport and after scrolling',flush=True)
        assert req(page,'TOGGLE',alias='demo-A')['ok']
        r=req(page,'STATUS')
        assert [p['disabled'] for p in r['monitor']['projects']]==[False,True,False]
        page.reload();expect(page.locator('#queueProjects')).to_contain_text('локальная пауза')
        page.screenshot(path=str(evidence/'paused.png'),full_page=True)
        with page.expect_download() as downloaded:page.locator('#exportBatch').click()
        downloaded.value.save_as(str(evidence/'batch-summary.json'))
        report=json.loads((evidence/'batch-summary.json').read_text())
        assert report['scope']=='ALBATCH_READ_ONLY' and report['revision']==3
        assert [p['alias'] for p in report['projects']]==projects
        assert 'https://chatgpt.com/' not in json.dumps(report)
        print('PASS isolated project pause and consolidated route-free report',flush=True)
        # Reproduce UAT stale snapshot + shared backoff in the actual installed popup.
        # Test fixture only; no real HTTP request, no change to live queue.
        saved=sw.evaluate("chrome.storage.local.get(['ap060_batch_observation','ap021_network'])")
        sw.evaluate("""async()=>{const x=await chrome.storage.local.get(['ap060_batch_observation','ap021_network']);await chrome.storage.local.set({ap060_batch_observation:{...x.ap060_batch_observation,at:Date.now()-181000,next:Date.now()+240000,error:'HTTP_403',meta:{http:403,reason:'FORBIDDEN_UNCLASSIFIED'}},ap021_network:{...x.ap021_network,next:Date.now()+240000}})}""")
        expect(page.locator('#handoffStatus')).to_contain_text('HTTP 403')
        expect(page.locator('#handoffStatus')).to_contain_text('Следующий разрешённый запрос через')
        expect(page.locator('#prepare')).to_be_disabled()
        expect(page.locator('#queueProjects')).to_contain_text('Нет актуальных данных')
        assert req(page,'MONITOR_REFRESH')['ok']
        assert sw.evaluate('globalThis.__smokeReads')==1
        with page.expect_download() as downloaded:page.locator('#exportBatch').click()
        downloaded.value.save_as(str(evidence/'backoff-summary.json'))
        report=json.loads((evidence/'backoff-summary.json').read_text())
        assert not report['fresh'] and report['network']['http']==403 and report['ageMs']>=180000
        assert report['delayReason'] and all(p['identity'] is None for p in report['projects'])
        page.screenshot(path=str(evidence/'backoff.png'),full_page=True)
        sw.evaluate("async x=>chrome.storage.local.set(x)",saved)
        expect(page.locator('#queueProjects')).to_contain_text('Готов к выполнению')
        expect(page.locator('#handoffStatus')).not_to_contain_text('HTTP 403')
        print('PASS actual popup backoff reason, countdown, report and local refresh without extra GET',flush=True)
        ctx.close()
        ctx,sw,page,base=launch()
        r=req(page,'STATUS')
        assert r['ok'] and r['monitor']['enabled'] and r['monitor']['revision']==3,r
        assert [p['disabled'] for p in r['monitor']['projects']]==[False,True,False]
        assert alarm(sw)
        assert sw.evaluate("chrome.storage.local.get('oneShotUiSmoke01').then(x=>x.oneShotUiSmoke01)")==legacy
        print('PASS actual browser restart preserves observation, pause, alarm and old receipt',flush=True)
        r=req(page,'STOP');assert r['ok'] and r['config']['paused'] and not r['monitor']['enabled'] and not alarm(sw),r
        r=req(page,'BIND',alias='autoLoop',consent=True);assert not r['ok'] and r['error']=='STOPPED',r
        r=req(page,'RESUME');assert r['ok'] and not r['config']['paused'] and not r['monitor']['enabled'] and not alarm(sw),r
        assert sw.evaluate("chrome.storage.local.get('oneShotUiSmoke01').then(x=>x.oneShotUiSmoke01)")==legacy
        print('PASS STOP and resume preserve receipt, no automatic monitor restart',flush=True)
        # Real Chrome storage round trip, same RESULT revision and repeated permitted GET.
        # Move only disposable fixture deadlines, not the production scheduler.
        result_q=copy.deepcopy(q);result_q['revision']=9
        for i,p in enumerate(result_q['projects']):
            value={'check':'triangular-sum','project':p['id'],'round':1,'value':1}
            p['rounds'][0].update(state='RESULT',claim={'input_commit':f'{i+1:040x}','run_id':100+i,'run_attempt':1},result={'value':value,'sha256':hashlib.sha256(json.dumps(value,separators=(',',':')).encode()).hexdigest()})
        sw.evaluate("""q=>{globalThis.__smokeReads=0;globalThis.fetch=async (url,options)=>{if(!url.includes('/contents/cloud-batch.json?ref=smoke/al-514-batch-2')||options.credentials!=='omit'||options.method)throw Error('UNEXPECTED_NETWORK');globalThis.__smokeReads++;return new Response(JSON.stringify({encoding:'base64',sha:'a'.repeat(40),content:btoa(JSON.stringify(q))}),{status:200});}}""",result_q)
        def due():
            sw.evaluate("""async()=>{const x=await chrome.storage.local.get(['ap060_batch_observation','ap021_network']);const now=Date.now();await chrome.storage.local.set({ap060_batch_observation:{...x.ap060_batch_observation,at:now-181000,next:now},ap021_network:{...x.ap021_network,next:now}})}""")
        due()
        r=req(page,'MONITOR_ON',consent=True);assert r['ok'] and r['monitor']['fresh'] and r['monitor']['revision']==9,r
        observed=sw.evaluate("chrome.storage.local.get('ap060_batch_observation').then(x=>JSON.stringify(x.ap060_batch_observation.snapshot))")
        print('Chrome reordered JSON keys: '+str(observed!=json.dumps(result_q,separators=(',',':'))),flush=True)
        assert req(page,'MONITOR_REFRESH')['ok'] and sw.evaluate('globalThis.__smokeReads')==1
        due()
        r=req(page,'MONITOR_REFRESH');assert r['ok'] and r['monitor']['fresh'] and r['monitor']['revision']==9 and r['monitor']['error'] is None,r
        assert sw.evaluate('globalThis.__smokeReads')==2
        # Explicit recursive key reorder of stored snapshot also cannot change history.
        sw.evaluate("""async()=>{const x=await chrome.storage.local.get('ap060_batch_observation');const sort=v=>Array.isArray(v)?v.map(sort):v&&typeof v==='object'?Object.fromEntries(Object.keys(v).sort().map(k=>[k,sort(v[k])])):v;await chrome.storage.local.set({ap060_batch_observation:{...x.ap060_batch_observation,snapshot:sort(x.ap060_batch_observation.snapshot),error:'QUEUE_UNAVAILABLE_OR_INVALID'}})}""")
        due()
        r=req(page,'MONITOR_REFRESH');assert r['ok'] and r['monitor']['fresh'] and r['monitor']['revision']==9 and r['monitor']['error'] is None,r
        assert sw.evaluate('globalThis.__smokeReads')==3
        assert r['monitor']['projects'][0]['identity']['run_id']==100
        assert req(page,'STOP')['ok']
        print('PASS actual Chrome repeated RESULT polls, reordered stored history and recovery from old error',flush=True)

        (evidence/'verdict.json').write_text(json.dumps({'status':'PASS','scope':'REAL_CHROMIUM_SYNTHETIC_NETWORK','browser_version':pw.chromium.executable_path.split('/')[-2],'live_chat':False,'live_cas':False,'groups':8},indent=2))
    finally:ctx.close()

    if '--live-read' not in sys.argv[3:]:
        print('SKIP live GitHub GET: requires explicit separately reviewed network probe',flush=True)
        sys.exit(0)
    # Separate fresh browser profile: one genuine public GitHub GET, no mock or credentials.
    # This branch contains only the STOP seed and README, no workflow or claims.
    ctx,sw,page,base=launch(live=True)
    try:
        assert req(page,'MONITOR_SOURCE',source='ALBATCH')['ok']
        r=req(page,'MONITOR_ON',consent=True)
        m=r.get('monitor',{})
        safe={'source':m.get('source'),'revision':m.get('revision'),'error':m.get('error'),'fresh':m.get('fresh'),'projects':m.get('projects',[]),'history':m.get('history',[])}
        (evidence/'live-read.json').write_text(json.dumps(safe,indent=2))
        assert r['ok'] and m['fresh'] and m['revision']==4,{'error':m.get('error'),'revision':m.get('revision')}
        assert [p['alias'] for p in m['projects']]==projects
        assert all(p['state']=='PAUSED' and p['centralStopped'] is True and p['identity'] is None for p in m['projects'])
        assert len(m['history'])==1 and m['history'][0]['http']==200,m['history']
        assert req(page,'MONITOR_REFRESH')['ok']
        assert len(req(page,'STATUS')['monitor']['history'])==1
        page.reload();expect(page.locator('#queueProjects')).to_contain_text('центральный STOP')
        page.screenshot(path=str(evidence/'live-stop.png'),full_page=True)
        assert req(page,'STOP')['ok']
        print('PASS genuine GitHub GET HTTP 200: all three projects central STOP, no early GET or write',flush=True)
        (evidence/'verdict.json').write_text(json.dumps({'status':'PASS','scope':'REAL_CHROMIUM_SYNTHETIC_AND_PUBLIC_STOP_READ','live_chat':False,'live_cas':False,'groups':7},indent=2))
    finally:ctx.close()
