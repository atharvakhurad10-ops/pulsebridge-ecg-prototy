from playwright.sync_api import sync_playwright,expect
import serve,threading,json
from pathlib import Path
from unittest.mock import patch
s=serve.start()
threading.Thread(target=s.serve_forever,daemon=True).start()
with sync_playwright() as pw:
    browser=pw.chromium.launch()
    p=browser.new_page(viewport={'width':1440,'height':950})
    errors=[]
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.goto('http://'+s.host)
    loc=p.locator
    expect(loc('#v0')).to_have_text('60.0')
    expect(loc('#classify')).to_have_text('Clean')
    p.screenshot(path='desktop.png',full_page=True)
    loc('#copy').click()
    loc('#compare button.primary').click()
    expect(loc('#match')).to_contain_text('match sample')
    loc('#trace').click()
    expect(loc('#freeze')).to_have_text('Resume')
    loc('#save').click()
    for k,label in [('noise','Noisy'),('flat','Flat'),('clip','Clipped'),('drift','Baseline drift'),('hum','Interference')]:
        loc('#source').click()
        loc('#pattern').select_option(k)
        loc('#apply').click()
        expect(loc('#classify')).to_have_text(label)
    loc('#save').click()
    loc('#details').click()
    expect(loc('#evaluation')).to_contain_text('Neural network')
    loc('nav button').nth(2).click()
    loc('#replayOpen').click()
    loc('#recordExample').click()
    expect(loc('#recordInfo')).to_contain_text('6000 samples')
    loc('#rate').fill('100')
    for data,expected in [(b'1,2\n3,4','Invalid sample'),(b'value\n0\n1\n2','3 samples')]:
        loc('#recordFile').set_input_files(dict(name='sample.csv',mimeType='text/csv',buffer=data))
        loc('#recordLoad').click()
        expect(loc('#recordInfo')).to_contain_text(expected)
    loc('#playFile').click()
    expect(loc('#clock')).to_have_text('0.03 / 0.03 s')
    loc('#replayClose').click()
    expect(loc('#recordInfo')).to_have_text('No file loaded')
    expect(loc('#difference')).to_contain_text('Average')
    loc('#rows button').first.click()
    expect(loc('#report')).to_contain_text('Signal quality report')
    p.pdf(path='sample.pdf',format='A4')
    with p.expect_download() as d:loc('#json').click()
    record=json.loads(d.value.path().read_text())
    assert record['format']=='pb-studio-1'
    loc('nav button').nth(3).click()
    loc('[name=note]').fill('<b>Demo only</b>')
    loc('#entry button').click()
    expect(loc('#entries')).to_contain_text('<b>Demo only</b>')
    p.reload()
    p.set_viewport_size({'width':390,'height':844})
    p.screenshot(path='mobile.png',full_page=True)
    for i in range(6):
        loc('nav button').nth(i).click()
        assert p.evaluate('document.documentElement.scrollWidth<=innerWidth'),i
    p.set_viewport_size({'width':1300,'height':900})
    loc('#profile').click()
    loc('#username').fill('tester')
    loc('#password').fill('testing123456')
    loc('#register').click()
    expect(loc('#profile')).to_have_text('tester')
    loc('#save').click()
    expect(loc('#syncStatus')).to_have_text('Saved to profile')
    p.reload()
    expect(loc('#profile')).to_have_text('tester')
    loc('nav button').nth(2).click()
    expect(loc('#rows button').first).to_have_text('Open')
    loc('#profile').click()
    loc('#logout').click()
    expect(loc('#profile')).to_have_text('Sign in')
    sequence=[7000]
    def response(ip,path):
        if path=='/':return b'PulseBridge SIMULATION ONLY'
        n=sequence[0]
        bpm,rr,q=[(60,1000,92),(75,800,88),(100,600,96)][((n-1)//6000)%3]
        return json.dumps(dict(seq=n,bpm=bpm,rr=rr,quality=q,wave=[bpm]*1500))
    s.can_join=True
    with patch.object(serve,'request',side_effect=response),patch.object(serve.bench_wifi,'join') as join:
        p.goto('http://'+s.host+'/start')
        expect(loc('#wifiBox')).to_be_visible()
        expect(loc('#v0')).to_have_text('—')
        expect(loc('#state')).to_have_text('Waiting for Wi-Fi')
        loc('#benchKey').fill('wrong')
        loc('#joinNow').click()
        expect(loc('#wifiResult')).to_contain_text('12 characters')
        join.assert_not_called()
        loc('#benchKey').fill('abcd 1234 ef56')
        loc('#joinNow').click()
        expect(loc('#wifiBox')).not_to_be_visible()
        expect(loc('#benchKey')).to_have_value('')
        expect(loc('#sample')).to_contain_text('#7000')
        join.assert_called_once_with('ABCD1234EF56')
        expect(loc('#mirrorId')).to_have_text('#7000')
        loc('#freeze').click()
        sequence[0]=12100
        expect(loc('#mirrorStats')).to_contain_text('Newest #12100')
        expect(loc('#v0')).to_have_text('75.0')
        expect(loc('#v1')).to_have_text('800.0')
        expect(loc('#v2')).to_have_text('88')
        expect(loc('#mirrorId')).to_have_text('#7000 · Held')
        loc('#follow').click()
        expect(loc('#v0')).to_have_text('100.0')
        expect(loc('#v1')).to_have_text('600.0')
        expect(loc('#v2')).to_have_text('96')
        loc('#findSeq').fill('7100')
        loc('#findFrame').click()
        expect(loc('#mirrorMsg')).to_contain_text('unavailable')
        loc('#findSeq').fill('7000')
        loc('#findFrame').click()
        expect(loc('#v0')).to_have_text('75.0')
        assert p.evaluate('snapshot().wave[0]')==75
        assert p.evaluate('snapshot().frames.at(-1).seq')==7000
        loc('#follow').click()
        sequence[0]=7000
        expect(loc('#mirrorId')).to_have_text('#7000')
        loc('#wifiOpen').click()
        loc('#lan').click()
        loc('#lanIp').fill('192.168.1.23')
        loc('#joinNow').click()
        expect(loc('#wifiBox')).not_to_be_visible()
        expect(loc('#ip')).to_have_value('192.168.1.23')
        join.assert_called_once()
        loc('#source').click()
        loc('#mode').select_option('demo')
        loc('#apply').click()
        loc('#source').click()
        loc('#mode').select_option('board')
        loc('#apply').click()
        expect(loc('#v0')).to_have_text('75.0')
        expect(loc('#state')).to_have_text('Signal unavailable',timeout=5000)
        expect(loc('#v0')).to_have_text('—')
        p.wait_for_timeout(650)
        expect(loc('#v0')).to_have_text('—')
        sequence[0]=7100
        expect(loc('#sample')).to_contain_text('#7100')
        expect(loc('#v0')).to_have_text('75.0')
        loc('#source').click()
        loc('#mode').select_option('demo')
        loc('#apply').click()
    loc('#profile').click()
    loc('#username').fill('tester')
    loc('#password').fill('testing123456')
    loc('#auth .primary').click()
    expect(loc('#profile')).to_have_text('tester')
    loc('#wearable').click()
    loc('#share').check()
    viewer=browser.new_page()
    viewer.goto('http://'+s.host)
    viewer.locator('#profile').click()
    viewer.locator('#username').fill('tester')
    viewer.locator('#password').fill('testing123456')
    viewer.locator('#auth .primary').click()
    expect(viewer.locator('#profile')).to_have_text('tester')
    viewer.locator('#wearable').click()
    viewer.evaluate("""()=>{
      window.writes=[];
      const port=new EventTarget();
      Object.assign(port,{open:async()=>{},close:async()=>{},
        readable:new ReadableStream({start(c){
          for(const s of ['Boot PB-H10-','DISPLAY-1'])c.enqueue(new TextEncoder().encode(s))
        }}),
        writable:new WritableStream({write(bytes){writes.push(Array.from(bytes))}})
      });
      Object.defineProperty(navigator,'serial',{value:{requestPort:async()=>port}})
    }""")
    viewer.locator('#serial').click()
    expect(viewer.locator('#display')).to_contain_text('ESP32 linked')
    viewer.locator('#watch').click()
    expect(loc('#status')).to_have_text('Waiting for a source')
    p.evaluate("""()=>{
      const channel=()=>({startNotifications:async()=>{},writeValueWithResponse:async a=>{window.command=Array.from(a)}});
      const channels={81:channel(),82:channel(),hr:channel()};
      const device=new EventTarget();
      const service={getCharacteristic:async key=>channels[key.startsWith('fb')?key.slice(6,8):'hr']};
      device.gatt={connected:true,disconnect(){},connect:async()=>({getPrimaryService:async()=>service})};
      Object.defineProperty(navigator,'bluetooth',{value:{requestDevice:async()=>device}});
      window.send=(key,bytes)=>channels[key].oncharacteristicvaluechanged({target:{value:new DataView(new Uint8Array(bytes).buffer)}});
      window.drop=()=>device.dispatchEvent(new Event('gattserverdisconnected'))
    }""")
    loc('#connect').click()
    p.wait_for_function('window.command !== undefined')
    assert p.evaluate('command')==[2,0,0,1,130,0,1,1,14,0]
    p.evaluate('send(82,[0,1,0,0,0,0,0,0,0,0,255,255,255,32,0,0])')
    assert p.evaluate('values')==[-1,32]
    expect(viewer.locator('#seq')).to_have_text('2')
    expect(loc('#bpm')).to_have_text('—')
    p.evaluate('send("hr",[16,60,0,4])')
    p.evaluate('send(82,[0,2,0,0,0,0,0,0,0,0,128,0,0])')
    expect(loc('#bpm')).to_have_text('60')
    expect(loc('#rr')).to_have_text('1000')
    expect(loc('#seq')).to_have_text('3')
    expect(viewer.locator('#seq')).to_have_text('3')
    expect(viewer.locator('#rr')).to_have_text('1000')
    expect(viewer.locator('#bpm')).to_have_text('60')
    expect(viewer.locator('#delivery')).to_contain_text('USB sample #3')
    assert viewer.evaluate('writes.map(a=>a[3])')==[2,3]
    viewer.evaluate("""()=>{for(let i=4;i<=10;i++)forward({seq:i,bpm:60,rr:1000,wave:[-1]})}""")
    expect(viewer.locator('#delivery')).to_contain_text('USB sample #9 · 0 queued · 1 skipped')
    assert viewer.evaluate('writes.map(a=>a[3])')==list(range(2,10))
    viewer.locator('#unlink').click()
    expect(viewer.locator('#display')).to_have_text('Display unlinked')
    encoded=p.evaluate('Array.from(encode({seq:3,bpm:60,rr:1000,wave:[-1,32,128]}))')
    assert len(encoded)==21 and sum(encoded)%256==0 and encoded[11:14]==[255]*3
    expect(loc('#seq')).to_have_text('—',timeout=5000)
    expect(viewer.locator('#seq')).to_have_text('—',timeout=5000)
    viewer.close()
    p.evaluate('drop()')
    expect(loc('#status')).to_have_text('H10 disconnected')
    p.goto(Path('PulseBridge-Studio.html').resolve().as_uri())
    expect(loc('#v0')).to_have_text('60.0')
    loc('#source').click()
    loc('#mode').select_option('board')
    expect(loc('#apply')).to_be_disabled()
    assert not errors,errors
    print('PASS TFT frame parity, freeze, gaps, reboot, mock H10 BLE, paired browser relay, serial encoding, stale display, desktop, mobile, offline, report PDF, export, classifier, comparison, mock PB-Bench and stale data')
    browser.close()
s.shutdown()
