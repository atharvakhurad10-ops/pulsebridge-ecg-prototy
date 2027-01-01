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
    for k,label in [('noise','Noisy'),('flat','Flat'),('clip','Clipped')]:
        loc('#source').click()
        loc('#pattern').select_option(k)
        loc('#apply').click()
        expect(loc('#classify')).to_have_text(label)
    loc('#save').click()
    loc('#details').click()
    expect(loc('#evaluation')).to_contain_text('100 / 100')
    loc('nav button').nth(2).click()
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
    sequence=[7000]
    def response(ip,path):
        if path=='/':return b'PulseBridge SIMULATION ONLY'
        return json.dumps(dict(seq=sequence[0],bpm=75,rr=800,quality=88,wave=[0]*1500))
    with patch.object(serve,'request',side_effect=response):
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
    p.goto(Path('PulseBridge-Studio.html').resolve().as_uri())
    expect(loc('#v0')).to_have_text('60.0')
    loc('#source').click()
    loc('#mode').select_option('board')
    expect(loc('#apply')).to_be_disabled()
    assert not errors,errors
    print('PASS desktop, mobile, offline, report PDF, export, classifier, comparison, mock PB-Bench and stale data')
    browser.close()
s.shutdown()
