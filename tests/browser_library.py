"""File:// integration check with isolated data; run explicitly with local Chrome."""
from pathlib import Path
import shutil
import tempfile

from playwright.sync_api import sync_playwright
from briefing.browser import export_library,export_status,activity
from briefing.settings import load,today
from briefing.source_pipeline import open_catalog
from briefing.store import State
from briefing_access.storage import ROOT,write_json


def main():
    with tempfile.TemporaryDirectory(dir=ROOT/'data',prefix='browser-test-') as temporary:
        root=Path(temporary);config=load(str(root.relative_to(ROOT)));config['exports']=root/'exports'
        state=State(config['state']);catalog=open_catalog(config);date=today(config)
        try:
            old=catalog.ingest('fixture-news','Original wording, 27B parameters.',{'title':'Fixture model release','kind':'article','provider':'Fixture newsletter','scope':'full_text','published_date':date,'captured_at':'2026-11-01T00:00:00Z'}, {'date':date,'newsletter':'Fixture newsletter'})
            catalog.ingest('fixture-news','Updated wording, 28B parameters. <script>window.SOURCE_EXECUTED=true</script>',{'title':'Fixture model release','kind':'article','provider':'Fixture newsletter','scope':'full_text','published_date':date,'captured_at':'2026-11-02T00:00:00Z'}, {'date':date,'newsletter':'Fixture newsletter'})
            catalog.ingest('fixture-bbg','Database replication with original source detail.',{'title':'ByteByteGo replication','kind':'article','provider':'ByteByteGo','scope':'email_article','published_date':date}, {'date':date,'newsletter':'ByteByteGo'})
            pack=config['exports']/'source-packs'/date/'revision-1'
            write_json(pack/'manifest.json',{'date':date,'revision':1,'outputs':{},'documents':[],'events':[]})
            export_library(state,config)
            # These files are added AFTER snapshot export, just like a NotebookLM download.
            short_date=date.replace('-','')[2:];sample=ROOT/'tests/fixtures/notebook-silence.m4a'
            single=pack/('briefing_'+short_date+'.m4a');shutil.copyfile(sample,single)
            html=(ROOT/'index.html').read_text().replace('<head>','<head><base href="'+ROOT.as_uri()+'/">').replace('src="data/briefing/browser/','src="'+(state.directory/'browser').as_uri()+'/')
            page_path=root/'index.html';page_path.write_text(html)
            with sync_playwright() as p:
                browser=p.chromium.launch(channel='chrome',headless=True)
                page=browser.new_page(viewport={'width':1440,'height':1050});errors=[];remote=[]
                page.on('pageerror',lambda error:errors.append(str(error)))
                page.on('request',lambda request:remote.append(request.url) if request.url.startswith(('http:','https:')) else None)
                page.goto(page_path.as_uri())
                page.wait_for_function("document.querySelector('#result-count').textContent.startsWith('2 sources')")
                page.locator('#collection').select_option('bbg');page.wait_for_function("document.querySelector('#result-count').textContent.startsWith('1 sources')")
                page.locator('.source-card').click();page.wait_for_function("document.querySelector('#reader h2').textContent === 'ByteByteGo replication'")
                assert 'Database replication' in page.locator('.source-body').inner_text()
                page.locator('#collection').select_option('');page.locator('#search').fill('28B')
                page.wait_for_function("document.querySelectorAll('.source-card').length === 1 && document.querySelector('#source-list').textContent.includes('Fixture model release')")
                page.locator('.source-card').click();page.wait_for_function("document.querySelector('#reader .source-body').textContent.includes('28B')")
                assert not page.evaluate('Boolean(window.SOURCE_EXECUTED)')
                page.get_by_text('Capture versions (2)',exact=True).click()
                page.locator('[data-version-id="'+old['id']+'"]').click()
                page.wait_for_function("document.querySelector('#reader .source-body').textContent.includes('27B')",timeout=5000)
                page.get_by_role('button',name='03 SQL workspace').click()
                def sql(text):
                    page.locator('#query').fill(text);page.locator('#execute').click();page.wait_for_function("!document.querySelector('#execute').disabled");return page.locator('#sql-message').inner_text()
                assert '1 rows' in sql('SELECT COUNT(*) AS count FROM sources')
                assert page.locator('#sql-results tbody').inner_text()=='2'
                assert 'read-only' in sql('DELETE FROM versions')
                assert '1000 rows' in sql('WITH RECURSIVE x(n) AS (SELECT 1 UNION ALL SELECT n+1 FROM x WHERE n<2000) SELECT n FROM x')
                assert page.locator('#csv').is_enabled()
                with page.expect_download() as download:page.locator('#csv').click()
                assert download.value.suggested_filename=='source-library-query.csv'
                page.locator('#query').fill('WITH RECURSIVE x(n) AS (SELECT 1 UNION ALL SELECT n+1 FROM x) SELECT sum(n) FROM x');page.locator('#execute').click();page.locator('#cancel').click()
                page.wait_for_function("!document.querySelector('#execute').disabled")
                assert 'cancelled' in page.locator('#sql-message').inner_text()
                assert '1 rows' in sql('SELECT 42 AS answer')
                with page.expect_popup() as popup:page.get_by_role('link',name='Database schema diagram').click()
                diagram=popup.value;diagram.wait_for_load_state();assert diagram.locator('svg').count()==1;diagram.close()
                page.get_by_role('button',name='02 Runs & output').click()
                page.wait_for_function("document.querySelectorAll('.audio-track audio').length === 1")
                assert page.locator('.audio-track audio').first.evaluate('(audio)=>audio.duration > 0')
                single.unlink()
                for part in [1,2]:shutil.copyfile(sample,pack/(f'briefing-{part:02}_'+short_date+'.m4a'))
                page.locator('#refresh').click()
                page.wait_for_function("document.querySelectorAll('.audio-track audio').length === 2")
                page.locator('.audio-track select').first.select_option('1.5')
                assert page.locator('.audio-track audio').first.evaluate('(audio)=>audio.playbackRate')==1.5
                volume=page.locator('.audio-volume').first
                volume.press('Home');volume.press('ArrowRight')
                assert abs(page.locator('.audio-track audio').first.evaluate('(audio)=>audio.volume')-0.01)<0.001
                seek=page.locator('.audio-seek').first;seek.press('Home');seek.press('ArrowRight')
                assert abs(page.locator('.audio-track audio').first.evaluate('(audio)=>audio.currentTime')-0.1)<0.05
                page.locator('.audio-track audio').evaluate_all('(items)=>items.forEach(a=>a.loop=true)')
                page.locator('.audio-track').first.get_by_role('button',name='Play ',exact=False).click()
                page.wait_for_function("!document.querySelector('.audio-track audio').paused")
                page.locator('.audio-track').nth(1).get_by_role('button',name='Play ',exact=False).click()
                page.wait_for_function("document.querySelector('.audio-track audio').paused && !document.querySelectorAll('.audio-track audio')[1].paused")
                page.locator('.audio-track').nth(1).get_by_role('button',name='Pause ',exact=False).click()
                assert page.locator('.audio-track audio').nth(1).evaluate('(audio)=>audio.paused')
                state.set('automation:daily',{'date':date,'status':'waiting_for_mail','reason':'Waiting for expected mail','next_check':date+'T11:30:00-05:00'});export_status(state,config)
                page.locator('#refresh').click();page.wait_for_function("document.querySelector('#status-badge').textContent === 'waiting'")
                assert page.locator('#view-runs').is_visible()
                with activity(state,config,date,'fixture-run') as update:
                    update('Retrieving linked sources',completed=2,total=8)
                    page.reload();page.wait_for_function("document.querySelector('#status-badge').textContent === 'running'")
                    assert '2 / 8' in page.locator('#processing').inner_text()
                state.set('automation:daily',{'date':date,'status':'failed','error':'Fixture retrieval failure'});export_status(state,config)
                page.reload();page.wait_for_function("document.querySelector('#status-badge').textContent === 'error'")
                page.locator('#theme').click();assert page.evaluate('document.documentElement.dataset.theme')=='dark'
                page.get_by_role('button',name='01 Library').click();page.set_viewport_size({'width':390,'height':844})
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
                assert not errors,errors
                assert not remote,remote
                browser.close()
            print('PASS: local file browsing, exact versions, SQL, CSV, cancellation/recovery, schema link, status refresh, added-later single/multipart M4A playback, themes, mobile layout; no network requests.')
        finally:catalog.close();state.db.close()


if __name__=='__main__':main()
