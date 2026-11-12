"""Source-only publication, exact wording, conservative dedup and schedule routing."""
import base64
import copy
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from briefing_access.storage import ROOT,write_json,write_private,file_sha256,utcnow
from briefing.source_catalog import Catalog
from briefing.source_capture import import_bbg,markdown
from briefing.source_pack import publish,split_text
from briefing.source_pipeline import make_plan,run,build
from support import SourceCase,email_bytes


class SourceCatalogTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(dir=ROOT/'data',prefix='source-test-');self.root=Path(self.temp.name)
        self.catalog=Catalog(self.root/'library')
    def tearDown(self):self.catalog.close();self.temp.cleanup()
    def source(self,key,text='Original claim: 27B parameters, 12 GB memory.',**extra):
        return self.catalog.ingest(key,text,{'title':key,'scope':'captured_text','provider':'Fixture','kind':'article',
            'published_date':'2026-11-01','captured_at':'2026-11-01T12:00:00+00:00','headings':[],**extra},{'date':'2026-11-10','newsletter':'Fixture'})
    def test_versions_blobs_appearances_notes_and_search_survive_reindex(self):
        a=self.source('one');b=self.source('two')
        self.assertNotEqual(a['document_id'],b['document_id']);self.assertEqual(a['text_path'],b['text_path'])
        self.catalog.note(a['document_id'],'My independent research question.')
        again=self.source('one');self.assertEqual(a['id'],again['id'])
        changed=self.source('one','Corrected result: 28B parameters.',captured_at='2026-11-02T12:00:00+00:00')
        self.assertEqual(a['document_id'],changed['document_id']);self.assertNotEqual(a['id'],changed['id'])
        self.assertEqual(len(self.catalog.search('27B memory')),2)
        self.assertEqual(len(self.catalog.rows('appearances')),3)
        self.assertEqual(self.catalog.export()['personal'][0]['text'],'My independent research question.')
        self.assertEqual(self.catalog.verify()['versions'],3)
        write_private(ROOT/a['text_path'],'tampered')
        with self.assertRaisesRegex(ValueError,'integrity'):self.catalog.verify()
    def test_background_requires_specific_overlap_and_excludes_future_duplicates_and_current(self):
        old=self.source('earlier',title='Database replication failover',published_date='2026-11-01')
        self.source('future','New text.',title='Database replication failover',published_date='2026-11-20')
        current=self.source('today','Current material.',title='Database replication failover at Example',published_date='2026-11-10',captured_at='2026-11-10T12:00:00+00:00')
        chosen=self.catalog.historical([current],'2026-11-10')
        self.assertEqual([r['version']['id'] for r in chosen],[old['id']])
        vague=self.source('vague','Unrelated.',title='AI model agents')
        self.assertEqual(self.catalog.historical([vague],'2026-11-10'),[])
        self.assertEqual(self.catalog.historical([current],'2026-11-10',0),[])
    def test_historical_dates_are_parsed_and_unknown_dates_do_not_qualify(self):
        older=self.source('older',title='Database replication failover',published_date='Sun, 01 Nov 2026 10:00:00 GMT')
        self.source('later','Future evidence.',title='Database replication failover',published_date='Sun, 22 Nov 2026 10:00:00 GMT')
        self.source('unknown','Undated.',title='Database replication failover',published_date='Last week')
        current=self.source('now','Current evidence.',title='Database replication failover today',published_date='2026-11-10')
        self.assertEqual([v['version']['id'] for v in self.catalog.historical([current],'2026-11-10')],[older['id']])
    def test_pack_keeps_wording_deduplicates_exact_captures_and_separates_events(self):
        original='Company reports a 27B model.\n\n    x = 12\nA second result is 95%.\n'
        a=self.source('one',original);b=self.source('two',original)
        e=self.source('event','Join the webinar December 9 at 10 AM PT.',kind='event',event={'original_schedule':'Dec 9, 10a PT'})
        settings={'background_documents':0,'maximum_pack_words':200000,'maximum_pack_characters':1800000}
        result=publish(self.catalog,'2026-11-10',[a,b,e],[],{'excluded_controls':[]},self.root/'exports',settings,make_visuals=False)
        path=ROOT/result['source_packs'][0];text=path.read_text();self.assertIn(original,text);self.assertEqual(text.count('Company reports a 27B model.'),1)
        self.assertNotIn('Join the webinar',text);self.assertIn('Join the webinar',(ROOT/result['events']).read_text())
        manifest=json.loads((ROOT/result['manifest']).read_text());self.assertEqual(len(manifest['duplicates']),1)
        self.assertEqual(manifest['model_calls'],0)
        again=publish(self.catalog,'2026-11-10',[a,b,e],[],{'excluded_controls':[]},self.root/'exports',settings,make_visuals=False)
        self.assertTrue(again['unchanged']);self.assertEqual(again['directory'],result['directory'])
    def test_splitting_preserves_every_character_including_code_indentation(self):
        text=('Heading\n\n    code = 123\n'+'word '*250+'\n')*3
        chunks=split_text(text,100,700)
        self.assertEqual(''.join(chunks),text);self.assertTrue(all(len(c)<=700 and len(c.split())<=100 for c in chunks))
    def test_bbg_read_only_import_keeps_code_tables_images_and_references(self):
        root=self.root/'bbg';site=root/'site';page=site/'articles/test.html'
        image=site/'assets/diagram.png';write_private(image,base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jRZkAAAAASUVORK5CYII='))
        write_private(page,'<article class="reading"><header>Ignore navigation</header><div class="prose"><h2>Replication failover</h2><p>Original body.</p><pre>  code = 1\n  return code</pre><table><tr><th>Model</th><th>GB</th></tr><tr><td>A</td><td>12</td></tr></table><img src="../assets/diagram.png" alt="Original diagram caption"></div></article>')
        data=[{'id':'test','title':'Test','original_title':'Test','date':'2026-11-01','kind':'Article','preview':False,'url':'articles/test.html','text':'Original body.'}]
        write_private(site/'search-index.js','window.LIBRARY = '+json.dumps(data)+';')
        import mailbox
        box=mailbox.mbox(self.root/'BBG')
        box.add(b'From: bbg@example.com\nMessage-ID: <bbg@example.com>\nSubject: Test\nDate: Sun, 1 Nov 2026 10:00:00 +0000\nContent-Type: text/html; charset=utf-8\n\n<div class="body markup"><p>Body.</p><h3>References</h3><ol><li><a href="https://example.com/source">Original source</a></li></ol><p>Unsubscribe</p></div>');box.flush();box.close()
        before={str(p):file_sha256(p) for p in root.rglob('*') if p.is_file()}
        report=import_bbg(self.catalog,root,self.root/'BBG');self.assertEqual(report['status'],'indexed')
        v=self.catalog.rows('versions')[0];text=self.catalog.text(v)
        self.assertIn('  code = 1\n  return code',text);self.assertIn('| Model | GB |',text)
        self.assertEqual(v['assets'][0]['label'],'Original diagram caption');self.assertEqual(v['references'][0]['url'],'https://example.com/source')
        self.assertEqual(self.catalog.rows('relations')[0]['relation'],'cites')
        self.assertEqual(before,{str(p):file_sha256(p) for p in root.rglob('*') if p.is_file()})
        import_bbg(self.catalog,root,self.root/'BBG');self.assertEqual(len(self.catalog.rows('versions')),1)
        # A matching exchange adds references; stale metadata must not poison
        # existing source evidence or silently replace original references.
        exchange={'schema_version':'bbg-source-library-1','search_index_sha256':file_sha256(site/'search-index.js'),
                  'articles':[{'id':'test','references':[{'url':'https://example.com/updated','label':'Updated reference'}]}]}
        write_json(site/'source-library.json',exchange)
        self.assertEqual(import_bbg(self.catalog,root,self.root/'BBG')['exchange_export'],'validated')
        self.assertEqual(self.catalog.get(v['document_id'])['references'][0]['url'],'https://example.com/updated')
        exchange['search_index_sha256']='wrong';write_json(site/'source-library.json',exchange)
        self.assertEqual(import_bbg(self.catalog,root,self.root/'BBG')['status'],'partial')
        self.assertEqual(self.catalog.get(v['document_id'])['references'][0]['url'],'https://example.com/source')
    def test_bbg_exchange_enriches_existing_identity_when_message_id_becomes_available(self):
        root=self.root/'bbg';site=root/'site';write_private(site/'articles/stable.html','<article class="reading"><div class="prose"><p>Original source body.</p></div></article>')
        rows=[{'id':'stable','title':'Folded subject','date':'2026-11-01','kind':'Article','preview':False,'url':'articles/stable.html','text':'Original source body.'}]
        write_private(site/'search-index.js','window.LIBRARY = '+json.dumps(rows)+';')
        import_bbg(self.catalog,root)
        original=self.catalog.rows('documents')[0]['id']
        write_json(site/'source-library.json',{'schema_version':'bbg-source-library-1','search_index_sha256':file_sha256(site/'search-index.js'),
            'articles':[{'id':'stable','original_message_id':'<newly-available@example.org>','references':[{'url':'https://example.org/reference','label':'Reference'}]}]})
        import_bbg(self.catalog,root)
        self.assertEqual(len(self.catalog.rows('documents')),1)
        self.assertEqual(self.catalog.get(original)['references'][0]['url'],'https://example.org/reference')
        self.assertEqual(self.catalog.get(original)['identity'],'bbg:stable')
        self.assertTrue(any(r['relation']=='source_message_id' and r['source_id']==original for r in self.catalog.rows('relations')))
    def test_visual_choice_changes_pack_identity_and_failure_leaves_prior_revision_intact(self):
        a=self.source('one');settings={'background_documents':0}
        first=publish(self.catalog,'2026-11-10',[a],[],{},self.root/'exports',settings,make_visuals=False)
        with patch('briefing.source_pack.visual_companions',return_value=[]) as renderer:
            second=publish(self.catalog,'2026-11-10',[a],[],{},self.root/'exports',settings,make_visuals=True)
        renderer.assert_called_once();self.assertNotEqual(first['directory'],second['directory'])
        with patch('briefing.source_pack.visual_companions',side_effect=ValueError('Broken diagram')):
            with self.assertRaisesRegex(ValueError,'Broken diagram'):
                publish(self.catalog,'2026-11-11',[a],[],{},self.root/'exports',settings,make_visuals=True)
        self.assertTrue((ROOT/first['manifest']).exists())
        self.assertFalse(list((self.root/'exports/source-packs/2026-11-11').glob('revision-*')))


class SourcePipelineTests(SourceCase):
    def setUp(self):
        super().setUp();self.config.update(pipeline='source_pack',generate_audio=False,source_library={'start_date':'2026-10-30','visual_companions':False})
    def test_run_and_rebuild_need_no_model_or_api_key_and_keep_unavailable_sources(self):
        source=self.root/'mail.eml';source.write_bytes(email_bytes())
        def capture(reader,original,alternative=None,title=None):
            from briefing_access.fetch import Reader
            cap=Reader._base(original,original,'original');cap.update(title='A reported change',status='unavailable',attempted_at='2026-10-30T14:00:00+00:00',reason='Paywall.')
            return cap
        with patch('briefing.source_pipeline.Reader.fetch',new=capture),patch.dict('sys.modules',{'briefing.client':None,'briefing.audio':None}):
            report,_=run(self.state,self.config,date='2026-10-30',eml_paths=[source])
            self.assertEqual(report['status'],'succeeded',report)
            self.assertEqual(report['candidate_destinations'],1)
            self.assertEqual(report['model_calls'],0)
            text=(ROOT/report['outputs']['source_packs'][0]).read_text();self.assertIn('details from the newsletter',text)
            self.assertIn('No readable article text',text)
            first=file_sha256(ROOT/report['outputs']['manifest'])
            rebuilt=build(self.state,self.config,'2026-10-30')
            self.assertTrue(rebuilt['outputs']['unchanged']);self.assertEqual(first,file_sha256(ROOT/rebuilt['outputs']['manifest']))
            # The independent catalog can be reconstructed from source-only
            # production evidence, without historical model output or fetching.
            from briefing.source_pipeline import index_sources
            restored=Catalog(self.root/'restored-library')
            try:
                index_sources(restored,self.state,self.config)
                expected=json.loads((ROOT/report['outputs']['library_additions']).read_text())['versions']
                for version in expected:self.assertEqual(restored.get(version['id'])['id'],version['id'])
            finally:restored.close()
    def test_unhandled_retrieval_failure_is_partial_and_mail_remains_retryable(self):
        source=self.root/'mail.eml';source.write_bytes(email_bytes())
        with patch('briefing.source_pipeline.Reader.fetch',side_effect=RuntimeError('Transport broke')):
            report,_=run(self.state,self.config,date='2026-10-30',eml_paths=[source])
        self.assertEqual(report['status'],'partial');self.assertEqual(len(self.state.pending()),1)
        self.assertEqual(report['retrieval_statuses'],{'missing_capture':1})
    def test_scheduled_worker_routes_to_source_pipeline_without_model_or_audio(self):
        from briefing.automation import scheduled_job,unit_files
        self.config['mailbox']=self.mbox([email_bytes()])
        self.state.set('initial_since','2026-10-30T00:00:00-04:00')
        with patch('briefing.source_pipeline.run',return_value=({'status':'succeeded','model_calls':0},None)) as worker,patch.dict('sys.modules',{'briefing.client':None,'briefing.audio':None}):
            report=scheduled_job(self.state,self.config,'daily',force=True)
        self.assertEqual(report['status'],'succeeded');worker.assert_called_once()
        self.assertNotIn('daily-briefing-events.timer',unit_files(self.config))
        self.assertIn('10:30:00 America/New_York',unit_files(self.config)['daily-briefing-daily.timer'])
    def test_bbg_reference_retrieval_is_one_hop_and_offline_build_does_not_fetch(self):
        from briefing.source_pipeline import bbg_references
        catalog=Catalog(self.root/'library')
        try:
            catalog.ingest('bbg:fixture','Body',{'title':'Fixture','provider':'ByteByteGo','kind':'article','scope':'email_article',
                'published_date':'2026-10-30','captured_at':'2026-10-30T12:00:00+00:00',
                'references':[{'url':'https://example.org/research','label':'Reference'}]}, {'date':'2026-10-30'})
            with patch('briefing.source_pipeline.Reader.fetch',side_effect=AssertionError('No network')):
                versions,outcomes=bbg_references(catalog,self.config,'2026-10-30',self.root/'capture')
            self.assertEqual(versions,[]);self.assertEqual(outcomes[0]['status'],'reference_not_captured')
            with patch('briefing.source_pipeline.Reader.fetch',side_effect=RuntimeError('Network failed')) as request:
                _,outcomes=bbg_references(catalog,self.config,'2026-10-30',self.root/'capture',fetch=True)
            request.assert_called_once();self.assertEqual(outcomes[0]['status'],'missing_capture')
        finally:catalog.close()


if __name__=='__main__':unittest.main()
