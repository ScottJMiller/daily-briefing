"""Real production state/collection/publication paths with deterministic model replies."""
import copy
from datetime import datetime
import json
import mailbox
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch,Mock
from jsonschema import Draft202012Validator,ValidationError

from briefing_access.storage import ROOT,read_json,write_json,file_sha256
from briefing.collect import collect,store_message
from briefing.settings import load
from briefing.store import State
from briefing.inventory import prepare,validate as validate_inventory
from briefing.runner import execute
from briefing.client import Luna
from briefing.edition import public_url
from briefing_eval.library import map_retrieval


def email_bytes(identifier='fixture',date='Fri, 30 Oct 2026 09:00:00 -0400',url='https://www.reuters.com/technology/story'):
    return ('From: KDnuggets <editor1@kdnuggets.com>\nTo: reader@example.com\nMessage-ID: <'+identifier+'@example.com>\nDate: '+date+'\nSubject: A reported change\nMIME-Version: 1.0\nContent-Type: text/plain; charset=utf-8\n\nA reported change: details from the newsletter.\nRead article '+url+'\nUnsubscribe https://example.com/unsubscribe\n').encode()

class FakeLuna:
    def __init__(self,config):self.config=config;self.metrics=[];self.calls=[]
    def usage(self):return {'test_only':True}
    def call(self,instructions,payload,schema,directory,validate_result=None,output_limit=4096):
        self.calls.append(payload)
        if 'links' in schema['properties']:
            value={'items':[{'key':'C1','title':'A reported change','kind':'article','category':'news','action':'include',
                'embedded_complete':False,'read_goal':'verification','question':'What does the primary report establish?','read_reason':'Inspect the source.'}],
                'links':{l['anchor_id']:{'item_key':None if 'unsubscribe' in l['label'].casefold() or 'unsubscribe' in l.get('context','').casefold() and l['anchor_id']=='L2' else 'C1',
                    'read':l['anchor_id']=='L1','reason':'Source' if l['anchor_id']=='L1' else 'Control'} for l in payload['links']}}
        elif 'item_id' in schema['properties']:
            value={'item_id':payload['item_id'],'record_type':'article','title':payload['title'],'category':'news',
                'reading_scope':payload['reading_scope'],'takeaway':'KDnuggets reports a change, with limited evidence.',
                'findings':[{'text':'The newsletter reports a change.','evidence_ids':[payload['documents'][0]['evidence_id']]}],
                'practical_value':[],'limitations':[{'text':'Only newsletter coverage was read.','evidence_ids':[payload['documents'][0]['evidence_id']]}],
                'sponsorship':'unknown','event':None}
        elif 'topics' in schema['properties']:value={'topics':[]}
        else:value={'title':'Afternoon Briefing — '+payload['edition_date'],'sections':[{'category':'news','heading':'What changed',
            'paragraphs':[{'text':'KDnuggets reports a change. The source remains behind a paywall, so this briefing relies on the newsletter coverage.',
                           'source_ids':[payload['articles'][0]['source_id']]}]}]}
        Draft202012Validator(schema).validate(value)
        if validate_result:validate_result(value)
        return value

class ProductionCase(unittest.TestCase):
    def setUp(self):
        (ROOT/'data').mkdir(exist_ok=True)
        self.temp=tempfile.TemporaryDirectory(dir=ROOT/'data',prefix='phase4-test-')
        self.root=Path(self.temp.name);self.config=load(str(self.root.relative_to(ROOT)))
        self.config['exports']=self.root/'exports';self.config['ledger']=self.root/'usage.sqlite'
        self.state=State(self.root/'state')
        self.sources=read_json(ROOT/'config/sources.json')['sources']
    def tearDown(self):self.state.db.close();self.temp.cleanup()
    def mbox(self,messages):
        path=self.root/'Daily Briefing';box=mailbox.mbox(path)
        for raw in messages:box.add(raw)
        box.flush();box.close();return path

class CollectionTests(ProductionCase):
    def test_initial_window_is_required_and_source_is_read_only(self):
        path=self.mbox([email_bytes()]);before=file_sha256(path)
        with self.assertRaisesRegex(ValueError,'First run requires'):collect(self.state,self.config,'run',mailbox_path=path)
        path.chmod(0o400)
        report=collect(self.state,self.config,'run',since='2026-10-30',mailbox_path=path)
        self.assertEqual(len(report['new_message_ids']),1);self.assertEqual(file_sha256(path),before)
        self.assertFalse(report['reader_writes_to_mailbox'])
    def test_late_synchronized_old_date_is_not_lost_or_historical_mail_backfilled(self):
        path=self.mbox([email_bytes('old','Wed, 28 Oct 2026 09:00:00 -0400'),email_bytes('current')])
        first=collect(self.state,self.config,'first','2026-10-30',path)
        self.assertEqual(first['initial_excluded_count'],1)
        box=mailbox.mbox(path);box.add(email_bytes('late','Thu, 29 Oct 2026 09:00:00 -0400'));box.flush();box.close()
        second=collect(self.state,self.config,'second',mailbox_path=path)
        self.assertEqual(len(second['new_message_ids']),1);self.assertEqual(len(self.state.pending()),2)
        self.assertEqual(len(collect(self.state,self.config,'third',mailbox_path=path)['new_message_ids']),0)
    def test_deleted_mail_and_duplicate_deliveries_do_not_duplicate_work(self):
        deleted=email_bytes('deleted').replace(b'MIME-Version:',b'X-Mozilla-Status: 0008\nMIME-Version:')
        path=self.mbox([email_bytes(),email_bytes(),deleted]);report=collect(self.state,self.config,'run','2026-10-30',path)
        self.assertEqual(len(report['new_message_ids']),1)
    def test_msf_is_never_used_as_mail(self):
        path=self.root/'Daily Briefing.msf';path.write_text('Index')
        with self.assertRaisesRegex(ValueError,'not the .msf'):collect(self.state,self.config,'run','2026-10-30',path)

class LibraryAndWorkflowTests(ProductionCase):
    @patch('briefing_access.fetch.Reader._http_attempt',side_effect=AssertionError('A known paywall must not be requested'))
    def test_full_workflow_keeps_paywall_scope_and_reuses_completed_run(self,http):
        path=self.root/'source.eml';path.write_bytes(email_bytes());client=FakeLuna(self.config)
        report,edition=execute(self.state,client,self.config,date='2026-10-30',eml_paths=[path])
        self.assertEqual(report['status'],'succeeded',report['errors'])
        article=self.state.records('articles')[0]
        self.assertEqual(article['summary']['scope'],'newsletter_only');self.assertEqual(article['reading_state'],'partial')
        self.assertIsNone(article['retrieval']['attempted_at']);http.assert_not_called()
        self.assertTrue((ROOT/edition['outputs']['reading_index_markdown']).exists())
        self.assertEqual(self.state.db.execute('SELECT count(*) FROM depth').fetchone()[0],1)
        calls=len(client.calls);report2,edition2=execute(self.state,client,self.config,date='2026-10-30',eml_paths=[path])
        self.assertEqual(edition2['id'],edition['id']);self.assertEqual(len(client.calls),calls)
        self.assertTrue(report2['unchanged_edition'])
    @patch('briefing_access.fetch.Reader._http_attempt',side_effect=AssertionError('No paywall request'))
    def test_straggler_is_collected_between_messages_and_included(self,http):
        path=self.mbox([email_bytes('first')]);count=0
        def scan(*args,**kwargs):
            nonlocal count
            count+=1
            if count==2:
                box=mailbox.mbox(path);box.add(email_bytes('late','Thu, 29 Oct 2026 09:00:00 -0400'));box.flush();box.close()
            return collect(*args,**kwargs)
        with patch('briefing.runner.collect',side_effect=scan):
            report,edition=execute(self.state,FakeLuna(self.config),self.config,date='2026-10-30',since='2026-10-30',mailbox_path=path)
        self.assertEqual(report['completed_messages'],2,report)
        self.assertEqual(report['remaining_mail'],0);self.assertGreaterEqual(count,4)

    @patch('briefing_access.fetch.Reader._http_attempt',side_effect=AssertionError('No paywall request'))
    def test_arrival_beyond_extension_remains_queued_without_waiting(self,http):
        from datetime import datetime as RealDateTime,timedelta,timezone
        path=self.mbox([email_bytes('first')]);count=0
        class Clock:
            calls=0;base=RealDateTime.now(timezone.utc)+timedelta(minutes=1)
            @classmethod
            def now(cls,tz=None):
                cls.calls+=1
                return cls.base+(timedelta(minutes=31) if cls.calls>1 else timedelta())
            fromisoformat=staticmethod(RealDateTime.fromisoformat)
        def scan(*args,**kwargs):
            nonlocal count
            count+=1
            if count==3:
                box=mailbox.mbox(path);box.add(email_bytes('beyond-extension'));box.flush();box.close()
            return collect(*args,**kwargs)
        with patch('briefing.runner.collect',side_effect=scan),patch('briefing.runner.datetime',Clock):
            report,edition=execute(self.state,FakeLuna(self.config),self.config,date='2026-10-30',since='2026-10-30',mailbox_path=path)
        self.assertEqual(report['completed_messages'],1,report)
        self.assertEqual(report['remaining_mail'],1);self.assertIsNotNone(report['late_arrival_deadline'])

    def test_real_item_transaction_rolls_back_record_depth_and_completion_together(self):
        bundle=read_json(ROOT/'examples/library.json');work='work';item={'id':bundle['articles'][0]['id']}
        self.state.db.execute('INSERT INTO item_work VALUES (?,?,?,?,NULL)',(work,'message',json.dumps(item),'pending'));self.state.db.commit()
        actual_hook=self.state.before_checkpoint
        def interrupt(*args):actual_hook(*args);raise InterruptedError('Injected interruption')
        with patch.object(self.state,'before_checkpoint',side_effect=interrupt):
            with self.assertRaises(InterruptedError):self.state.commit_item(bundle,'atomic',{'reading_scope':'full_text'},work,item,'completed',None)
        self.assertEqual(self.state.records('articles'),[])
        self.assertEqual(self.state.db.execute('SELECT count(*) FROM depth').fetchone()[0],0)
        self.assertEqual(self.state.db.execute('SELECT status FROM item_work').fetchone()[0],'pending')
        self.state.commit_item(bundle,'resumed',{'reading_scope':'full_text'},work,item,'completed',None)
        self.assertEqual(self.state.db.execute('SELECT status FROM item_work').fetchone()[0],'completed')
    def test_numeric_positions_are_not_persistent_ids(self):
        self.state.apply(read_json(ROOT/'examples/library.json'),'example')
        with self.assertRaises(ValueError):self.state.resolve('1')
    def test_arxiv_pdf_destinations_are_changed_to_abstract_pages(self):
        from briefing.reading import ReadingReader
        self.assertEqual(ReadingReader.rewrite_url('https://arxiv.org/pdf/2610.12345.pdf'),'https://arxiv.org/abs/2610.12345')
        self.assertEqual(ReadingReader.rewrite_url('https://example.com/pdf/2610.12345'),'https://example.com/pdf/2610.12345')

    def test_known_paywall_skip_does_not_fabricate_an_attempt_timestamp(self):
        retrieval=map_retrieval('newsletter_only',[{'status':'unavailable','attempted_at':None,'reason':'Policy skip.'}],{},'article','2026-10-30T12:00:00Z')
        self.assertEqual(retrieval['status'],'pending');self.assertIsNone(retrieval['attempted_at'])
    def test_writer_lock_rejects_a_second_writer(self):
        other=State(self.root/'state')
        try:
            with self.state.locked():
                with self.assertRaisesRegex(ValueError,'Another briefing writer'):
                    with other.locked():pass
        finally:other.db.close()

class ReadingProtocolTests(ProductionCase):
    def test_evidence_enum_does_not_leak_into_identity_or_prose_fields(self):
        from briefing.reading import summarize
        from briefing_eval.contract import SCHEMA
        packet={'item_id':'a-stable-item','title':'A reported change','kind':'article','reading_scope':'newsletter_only',
            'newsletter':'KDnuggets','email_date':'2026-10-30T12:00:00Z',
            'documents':[{'evidence_id':'Eprecise','scope':'newsletter_only','text':'A measured change.'}]}
        class InspectClient(FakeLuna):
            def call(inner,instructions,payload,schema,*args,**kwargs):
                self.assertEqual(schema['properties']['item_id']['enum'],['a-stable-item'])
                self.assertNotIn('enum',schema['properties']['takeaway'])
                self.assertNotIn('enum',schema['properties']['title'])
                claim=schema['properties']['findings']['items']['properties']
                self.assertNotIn('enum',claim['text'])
                self.assertEqual(claim['evidence_ids']['items']['enum'],['Eprecise'])
                return super().call(instructions,payload,schema,*args,**kwargs)
        summarize(InspectClient(self.config),packet,self.root/'calls')
        self.assertNotIn('enum',SCHEMA['properties']['item_id'])

    @patch('briefing_access.fetch.Reader._http_attempt',side_effect=AssertionError('No paywall request'))
    def test_failed_summary_retains_a_saveable_article_and_an_unfinished_task(self,http):
        class FailingNotes(FakeLuna):
            def call(inner,instructions,payload,schema,*args,**kwargs):
                if 'item_id' in schema['properties']:raise ValueError('Rejected summary')
                return super().call(instructions,payload,schema,*args,**kwargs)
        path=self.root/'source.eml';path.write_bytes(email_bytes())
        report,edition=execute(self.state,FailingNotes(self.config),self.config,date='2026-10-30',eml_paths=[path])
        self.assertEqual(report['status'],'partial')
        article=self.state.records('articles')[0]
        self.assertIsNone(article['summary']);self.assertEqual(article['reading_state'],'pending')
        self.state.update_personal(article['id'],'saved')
        self.assertEqual(self.state.records('articles')[0]['queue_state'],'saved')
        self.assertEqual(self.state.db.execute('SELECT status FROM item_work').fetchone()[0],'failed')

    @patch('briefing_access.fetch.Reader._http_attempt',side_effect=AssertionError('No paywall request'))
    def test_portable_export_keeps_original_assets_and_personal_note(self,http):
        from briefing.exports import export_library
        path=self.root/'source.eml';path.write_bytes(email_bytes())
        report,edition=execute(self.state,FakeLuna(self.config),self.config,date='2026-10-30',eml_paths=[path])
        article=self.state.records('articles')[0];self.state.update_personal(article['id'],'note','Keep my own assessment.')
        exported=export_library(self.state,self.root/'backups');bundle=read_json(exported/'library.json')
        self.assertEqual(bundle['notes'][0]['body_markdown'],'Keep my own assessment.')
        for message in bundle['messages']:
            self.assertTrue((exported/message['raw_path']).exists())
            self.assertTrue((exported/message['normalized_path']).exists())
        self.assertTrue((exported/'articles'/(article['id']+'.md')).exists())
        for edition in bundle['editions']:
            for path in edition['outputs'].values():
                if path:self.assertTrue((exported/path).exists())
        newer=export_library(self.state,self.root/'backups')
        self.assertNotEqual(exported,newer)


    def test_deep_dive_reads_supporting_source_and_preserves_user_note(self):
        from briefing.dive import run_dive
        from briefing_access.storage import write_private,relative,sha256
        bundle=read_json(ROOT/'examples/library.json')
        bundle['articles'][0]['urls'].update(canonical='https://example.com/primary',direct='https://example.com/primary',resolution_method='original')
        self.state.apply(bundle,'example')
        article=bundle['articles'][0];primary=article['urls']['canonical'] or article['urls']['direct']
        primary_text=self.root/'primary.txt';support_text=self.root/'support.txt';html=self.root/'page.html'
        write_private(primary_text,'The original method processes one record at a time.')
        write_private(support_text,'The supporting guide documents streaming and its memory tradeoffs.')
        write_private(html,'<article><a href="https://example.com/support">Streaming reference</a></article>')
        def capture(identifier,text,url,page=None):
            return {'id':identifier,'status':'full_text','title':'Source '+identifier,'text_path':relative(text),
                'text_sha256':file_sha256(text),'html_path':relative(page) if page else None,
                'html_sha256':file_sha256(page) if page else None,'canonical_url':url,'resolved_url':url,'direct_url':url,'original_url':url}
        fetched=[capture('primary',primary_text,primary,html),capture('support',support_text,'https://example.com/support')]
        class DiveClient(FakeLuna):
            def call(inner,instructions,payload,schema,*args,**kwargs):
                if 'reads' in schema['properties']:result={'reads':[{'source_id':'S1','question':'What are the streaming tradeoffs?'}]}
                else:result={'takeaway':'Streaming trades eager loading for incremental work.',
                    'findings':[{'text':'The supporting guide discusses memory tradeoffs.','evidence_ids':['R2']}],
                    'practical_value':[],'limitations':[{'text':'Only these two selected sources were read.','evidence_ids':['R1','R2']}]}
                Draft202012Validator(schema).validate(result)
                validator=kwargs.get('validate_result') or (args[1] if len(args)>1 else None)
                if validator:validator(result)
                return result
        self.state.queue_dive(article['id'],'What are the practical tradeoffs?')
        self.assertEqual(self.state.get('dive_question:'+article['id']),'What are the practical tradeoffs?')
        with patch('briefing.dive.Sources') as reader:
            reader.return_value.fetch.side_effect=fetched
            output=run_dive(self.state,DiveClient(self.config),article['id'],'What are the practical tradeoffs?')
        self.assertTrue(output.exists());updated=self.state.resolve(article['id'])[1]
        self.assertEqual(updated['deep_dive']['status'],'completed')
        self.assertEqual(updated['reading_state'],article['reading_state'])
        self.assertEqual(self.state.records('notes')[0]['body_markdown'],bundle['notes'][0]['body_markdown'])


class InventoryTests(ProductionCase):
    def prepare(self):
        from briefing_access.mail import normalize_message
        message=normalize_message(email_bytes(),self.sources);source=next(s for s in self.sources if s['id']==message['source_id'])
        payload,schema=prepare(message,source);client=FakeLuna(self.config)
        value=client.call('',payload,schema,self.root)
        return message,payload,schema,value
    def test_schema_requires_exactly_one_slot_per_link(self):
        message,payload,schema,value=self.prepare();del value['links']['L2']
        with self.assertRaises(ValidationError):Draft202012Validator(schema).validate(value)
        value['links']['L2']={'item_key':None,'read':False,'reason':'Control'};value['links']['imaginary']=value['links']['L2']
        with self.assertRaises(ValidationError):Draft202012Validator(schema).validate(value)
    def test_control_links_cannot_be_selected_for_fetching(self):
        message,payload,schema,value=self.prepare();value['links']['L2'].update(item_key='C1',read=True)
        with self.assertRaisesRegex(ValueError,'control link'):validate_inventory(payload,value,message)
    def test_exhaustive_article_cannot_be_omitted_or_unread(self):
        message,payload,schema,value=self.prepare();value['links']['L1']['read']=False;value['items'][0]['read_goal']='none'
        with self.assertRaisesRegex(ValueError,'Exhaustive'):validate_inventory(payload,value,message)
    def test_distinct_medium_posts_are_not_merged_as_aliases(self):
        message,payload,schema,value=self.prepare()
        message['links'][0]['url']='https://medium.com/@writer/first-aaaaaaaaaaaa'
        message['links'][1]['url']='https://medium.com/@writer/second-bbbbbbbbbbbb'
        value['links']['L2'].update(item_key='C1',read=True)
        with self.assertRaisesRegex(ValueError,'Different Medium posts'):validate_inventory(payload,value,message)

    def test_duplicate_group_keys_are_rejected(self):
        message,payload,schema,value=self.prepare();value['items'].append(copy.deepcopy(value['items'][0]))
        with self.assertRaisesRegex(ValueError,'distinct C1'):validate_inventory(payload,value,message)

class BudgetTests(ProductionCase):
    @patch('briefing.client.api_key',return_value='test-placeholder')
    @patch('requests.post')
    def test_successful_response_cache_prevents_duplicate_charges(self,post,key):
        post.return_value=Mock(status_code=200)
        post.return_value.json.return_value={'status':'completed','model':'gpt-6-luna','usage':{'input_tokens':50,'output_tokens':20},
            'output':[{'type':'message','content':[{'type':'output_text','text':'{"value":"ok"}'}]}]}
        client=Luna(self.config);schema={'type':'object','properties':{'value':{'type':'string'}},'required':['value'],'additionalProperties':False}
        first=client.call('Test',{'text':'Safe'},schema,self.root/'calls')
        second=client.call('Test',{'text':'Safe'},schema,self.root/'calls')
        self.assertEqual(first,second);self.assertEqual(post.call_count,1)
        client.ledger.db.close()
    @patch('briefing.client.api_key',return_value='test-placeholder')
    @patch('requests.post')
    def test_budget_exhaustion_blocks_request_before_network(self,post,key):
        self.config['monthly_budget_usd']='0.000001';client=Luna(self.config)
        with self.assertRaises(ValueError):client.call('Test',{'text':'Safe'},{'type':'object'},self.root/'calls')
        post.assert_not_called();client.ledger.db.close()
    @patch('briefing.client.api_key',return_value='test-placeholder')
    @patch('requests.post',side_effect=__import__('requests').Timeout('Unknown delivery'))
    def test_uncertain_network_outcomes_keep_their_reservations(self,post,key):
        client=Luna(self.config)
        with self.assertRaises(ValueError):client.call('Test',{'text':'Safe'},{'type':'object'},self.root/'calls')
        rows=client.ledger.db.execute("SELECT status FROM reservations WHERE evaluation LIKE 'production:%'").fetchall()
        self.assertEqual([r[0] for r in rows],['reserved','reserved']);self.assertEqual(post.call_count,2)
        client.ledger.db.close()
    def test_personalized_wrappers_and_token_urls_are_not_exported_as_public_sources(self):
        self.assertIsNone(public_url('https://link.mail.beehiiv.com/v2/c/private'))
        self.assertIsNone(public_url('https://example.com/story?token=secret'))
        self.assertEqual(public_url('https://example.com/story?utm_source=email'),'https://example.com/story')
