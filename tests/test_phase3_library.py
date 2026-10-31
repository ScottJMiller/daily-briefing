"""Actual library transaction, canonical identity and scope-migration checks."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
import uuid

from briefing_eval.library import LibraryStore, map_retrieval, enrich_event

ROOT=Path(__file__).resolve().parents[1]

class LibraryPersistenceTests(unittest.TestCase):
    def setUp(self):
        self.directory=tempfile.TemporaryDirectory()
        self.store=LibraryStore(Path(self.directory.name)/'library.sqlite')
        self.example=json.loads((ROOT/'examples/library.json').read_text())
        self.example['bundle_kind']='evaluation'

    def tearDown(self):
        self.store.db.close();self.directory.cleanup()

    def test_rerun_does_not_duplicate_records_or_erase_notes_and_saved_state(self):
        self.store.apply(self.example,'first')
        article=self.example['articles'][0]
        event=self.example['events'][0]
        # Real user edits in the persisted database, followed by regenerated input.
        article['queue_state']='saved';article['deep_dive']['status']='pending'
        event['intent']='saved';event['registration_status']='registered'
        note=self.example['notes'][0];note['body_markdown']='My revised personal note.'
        with self.store.db:
            for kind,record in [('articles',article),('events',event),('notes',note)]:
                self.store.db.execute('UPDATE records SET payload=? WHERE id=?',(json.dumps(record),record['id']))
        incoming=json.loads((ROOT/'examples/library.json').read_text())
        self.store.apply(incoming,'second')
        bundle=self.store.export()
        self.assertEqual(len(bundle['articles']),1)
        self.assertEqual(bundle['articles'][0]['queue_state'],'saved')
        self.assertEqual(bundle['articles'][0]['deep_dive']['status'],'pending')
        self.assertEqual(bundle['events'][0]['registration_status'],'registered')
        self.assertEqual(bundle['notes'][0]['body_markdown'],'My revised personal note.')

    def test_canonical_alias_merge_preserves_stable_identity_and_discovery(self):
        original=self.example['articles'][0]['id']
        self.example['articles'][0]['urls']['canonical']='https://example.com/tutorial?utm_source=first'
        self.store.apply(self.example,'first')
        incoming=copy.deepcopy(self.example)
        new=str(uuid.uuid4());incoming['articles'][0]['id']=new
        incoming['articles'][0]['urls']['canonical']='https://example.com/tutorial?utm_source=second'
        incoming['articles'][0]['discovery'][0]['locator']='Another editorial anchor'
        incoming['topics'][0]['article_ids']=[new]
        incoming['relationships'][0]['subject_id']=new
        incoming['notes']=[]
        mapping=self.store.apply(incoming,'second')
        bundle=self.store.export()
        self.assertEqual(mapping[new],original)
        self.assertEqual(len(bundle['articles']),1)
        self.assertEqual(bundle['articles'][0]['id'],original)
        self.assertEqual(len(bundle['articles'][0]['discovery']),2)
        self.assertEqual(bundle['topics'][0]['article_ids'],[original])

    def test_repeated_confirmed_event_merges_and_preserves_intent(self):
        event=self.example['events'][0]
        event.update(registration_url='https://events.example/specific',schedule_status='confirmed',intent='saved')
        self.store.apply(self.example,'first')
        incoming=copy.deepcopy(self.example)
        new=str(uuid.uuid4());incoming['events'][0]['id']=new
        incoming['events'][0]['starts_at']='2026-10-29T10:00:00Z'
        incoming['events'][0]['intent']='candidate'
        incoming['relationships']=[];incoming['notes']=[]
        mapping=self.store.apply(incoming,'repeat')
        self.assertEqual(mapping[new],event['id'])
        self.assertEqual(len(self.store.export()['events']),1)
        self.assertEqual(self.store.export()['events'][0]['intent'],'saved')
        incoming['events'][0]['id']=str(uuid.uuid4())
        incoming['events'][0]['starts_at']='2026-11-05T10:00:00Z'
        incoming['events'][0]['ends_at']='2026-11-05T11:00:00Z'
        self.store.apply(incoming,'different-session')
        self.assertEqual(len(self.store.export()['events']),2)

    def test_later_replay_page_does_not_replace_original_live_invitation(self):
        event=copy.deepcopy(self.example['events'][0])
        enriched=enrich_event(event,[{'id':'later-replay','event_details':{'availability':'on_demand','registration_url':'https://events.example/replay'}}])
        self.assertEqual(enriched['attendance_mode'],'live')
        self.assertEqual(enriched['starts_at'],self.example['events'][0]['starts_at'])

    def test_same_topic_different_urls_are_not_merged(self):
        self.store.apply(self.example,'first')
        incoming=copy.deepcopy(self.example)
        new=str(uuid.uuid4());incoming['articles'][0]['id']=new
        incoming['articles'][0]['urls']['canonical']='https://other.example/reporting'
        incoming['topics']=[];incoming['relationships']=[];incoming['notes']=[]
        self.store.apply(incoming,'second')
        self.assertEqual(len(self.store.export()['articles']),2)

    def test_same_topic_keeps_distinct_reporting_on_later_apply(self):
        self.store.apply(self.example,'first')
        incoming=copy.deepcopy(self.example)
        new=str(uuid.uuid4());incoming['articles'][0]['id']=new
        incoming['articles'][0]['urls']['canonical']='https://other.example/reporting'
        incoming['topics'][0]['article_ids']=[new]
        incoming['relationships']=[];incoming['notes']=[]
        self.store.apply(incoming,'second')
        topic=self.store.export()['topics'][0]
        self.assertEqual(set(topic['article_ids']),{self.example['articles'][0]['id'],new})

    def test_real_library_interruption_does_not_commit_records_or_checkpoint(self):
        with self.assertRaises(InterruptedError):self.store.apply(self.example,'interrupted',True)
        self.assertEqual(self.store.db.execute('SELECT count(*) FROM records').fetchone()[0],0)
        self.assertEqual(self.store.db.execute('SELECT count(*) FROM checkpoints').fetchone()[0],0)
        self.store.apply(self.example,'resumed')
        self.assertEqual(len(self.store.export()['articles']),1)

    def test_email_only_discovery_never_downgrades_a_completed_article(self):
        article=self.example['articles'][0]
        article['urls']['canonical']='https://example.com/source'
        article['retrieval'].update(status='full_text',method='http',attempted_at='2026-10-29T00:07:00Z',
          retrieved_at='2026-10-29T00:07:01Z',snapshot_path='data/captured.txt',snapshot_sha256='a'*64,reason=None)
        article['summary']['scope']='full_text';article['reading_state']='completed'
        article['title_status']='confirmed'
        self.store.apply(self.example,'full_read')
        incoming=json.loads((ROOT/'examples/library.json').read_text())
        incoming['articles'][0]['urls']['canonical']='https://example.com/source'
        incoming['articles'][0]['authors']=[]
        incoming['articles'][0]['title']='A later newsletter headline'
        incoming['articles'][0]['discovery'][0]['locator']='New email anchor'
        self.store.apply(incoming,'newsletter_coverage')
        saved=self.store.export()['articles'][0]
        self.assertEqual(saved['retrieval']['status'],'full_text')
        self.assertEqual(saved['summary']['scope'],'full_text')
        self.assertEqual(saved['reading_state'],'completed')
        self.assertEqual(saved['title'],article['title'])
        self.assertEqual(saved['authors'],article['authors'])
        self.assertEqual(len(saved['discovery']),2)

    def test_invalid_model_completion_cannot_advance_library_checkpoint(self):
        self.example['articles'][0]['reading_state']='completed'
        with self.assertRaises(ValueError):self.store.apply(self.example,'invalid')
        self.assertEqual(self.store.db.execute('SELECT count(*) FROM checkpoints').fetchone()[0],0)

class ScopeMappingTests(unittest.TestCase):
    def setUp(self):
        self.capture={'status':'full_text','method':'medium_rss','attempted_at':'2026-10-29T10:00:00Z',
                      'retrieved_at':'2026-10-29T10:00:01Z','text_path':'private/source.txt','text_sha256':'a'*64,
                      'reason':'RSS content:encoded'}

    def test_medium_rss_full_text_keeps_snapshot_and_reason(self):
        r=map_retrieval('full_text',[self.capture],{},'article','2026-10-30T12:00:00Z')
        self.assertEqual(r['status'],'full_text');self.assertEqual(r['snapshot_sha256'],'a'*64)
        self.assertIn('medium_rss',r['reason'])

    def test_paper_abstract_and_video_description_do_not_mark_full_article_read(self):
        for scope in ['abstract','video_description']:
            r=map_retrieval(scope,[self.capture],{},'article','2026-10-30T12:00:00Z')
            self.assertEqual(r['status'],'excerpt_only')
            self.assertIn(scope,r['reason'])

    def test_title_only_does_not_fabricate_retrieval_time_or_body(self):
        c={**self.capture,'status':'title_only'}
        r=map_retrieval('title_only',[c],{},'article','2026-10-30T12:00:00Z')
        self.assertEqual(r['status'],'unavailable');self.assertIsNone(r['retrieved_at']);self.assertIsNone(r['snapshot_path'])
        self.assertEqual(r['attempted_at'],self.capture['attempted_at'])

    def test_email_first_does_not_borrow_historical_full_article_access(self):
        r=map_retrieval('newsletter_only',[self.capture],{},'article','2026-10-30T12:00:00Z')
        self.assertEqual(r['status'],'pending');self.assertIsNone(r['attempted_at']);self.assertIsNone(r['snapshot_path'])

if __name__=='__main__':unittest.main()
