"""Read-only snapshots preserve source text, provenance and observable run state."""
import base64
import json
import sqlite3
from unittest.mock import patch

from briefing.browser import export_library,export_status,activity,directory,refresh
from briefing.source_pipeline import open_catalog
from briefing_access.storage import write_json,utcnow
from support import SourceCase


def payload(path):return json.loads(path.read_text().split(' = ',1)[1].rstrip(';\n'))


class BrowserSnapshotTests(SourceCase):
    def test_relational_snapshot_keeps_versions_exact_text_notes_and_provenance(self):
        c=open_catalog(self.config)
        try:
            old=c.ingest('test','Original <script>not markup</script>\n    code = 12',
                         {'title':'First title','provider':'ByteByteGo','scope':'excerpt','captured_at':'2026-11-01T10:00:00Z'},
                         {'date':'2026-11-01','newsletter':'Fixture'})
            new=c.ingest('test','Updated 27B model, 12 GB.',
                         {'title':'New title','provider':'ByteByteGo','scope':'full_text','captured_at':'2026-11-02T10:00:00Z'},
                         {'date':'2026-11-02','newsletter':'Fixture'})
            c.note(new['id'],'My personal question');c.relate(new['document_id'],'cites','https://example.com',{})
            original=c.path.read_bytes()
            result=export_library(self.state,self.config);self.assertEqual(result['documents'],1);self.assertEqual(result['versions'],2)
            self.assertEqual(c.path.read_bytes(),original)
            snapshot=payload(directory(self.config)/'library.js');db=sqlite3.connect(':memory:');db.deserialize(base64.b64decode(snapshot['database']))
            try:
                self.assertEqual(db.execute('SELECT body FROM sources').fetchone()[0],'Updated 27B model, 12 GB.')
                self.assertEqual(db.execute('SELECT body FROM versions WHERE id=?',(old['id'],)).fetchone()[0],c.text(old))
                self.assertEqual(db.execute('SELECT count(*) FROM sources s JOIN appearances a ON a.document_id=s.document_id').fetchone()[0],2)
                self.assertEqual(db.execute('SELECT text FROM notes').fetchone()[0],'My personal question')
                self.assertEqual(db.execute('SELECT relation FROM relations').fetchone()[0],'cites')
            finally:db.close()
        finally:c.close()

    def test_progress_failure_waiting_and_stale_process_are_distinct(self):
        self.state.set('automation:daily',{'date':__import__('briefing.settings',fromlist=['today']).today(self.config),'status':'waiting_for_mail','next_check':'2026-11-12T11:30:00-05:00'})
        self.assertEqual(export_status(self.state,self.config)['status'],'waiting')
        with activity(self.state,self.config,'2026-11-12','test-run') as update:
            update('Fetching articles',completed=2,total=9)
            running=payload(directory(self.config)/'status.js');self.assertEqual(running['status'],'running')
            self.assertEqual(running['progress']['completed'],2)
        self.assertEqual(json.loads((directory(self.config)/'progress.json').read_text())['status'],'idle')
        with self.assertRaisesRegex(ValueError,'Fixture failure'):
            with activity(self.state,self.config,'2026-11-12','failed-run'):raise ValueError('Fixture failure')
        self.assertEqual(json.loads((directory(self.config)/'progress.json').read_text())['status'],'failed')
        write_json(directory(self.config)/'progress.json',{'status':'running','pid':99999999,'process_start':'0','date':'2026-11-12'})
        self.assertEqual(export_status(self.state,self.config)['progress']['status'],'interrupted')

    def test_pack_files_and_companions_resolve_relative_to_manifest(self):
        folder=self.config['exports']/'source-packs/2026-11-12/revision-1';folder.mkdir(parents=True)
        (folder/'source-pack.md').write_text('Original source pack');(folder/'visual.pdf').write_bytes(b'fixture')
        (folder/'briefing-01_261112.m4a').write_bytes(b'fixture audio')
        (folder/'briefing_261111.m4a').write_bytes(b'wrong date')
        (folder/'events.ics').write_text('BEGIN:VCALENDAR\r\nEND:VCALENDAR\r\n')
        write_json(folder/'manifest.json',{'date':'2026-11-12','revision':1,'outputs':{'source_packs':[str(folder/'source-pack.md')]},
                   'visual_companions':[{'pdf':'visual.pdf'}]})
        pack=export_status(self.state,self.config)['packs'][0]
        self.assertIn('file://',pack['files'][0]['href'])
        self.assertTrue(any(f['href']==(folder/'visual.pdf').as_uri() for f in pack['files']))
        self.assertEqual([a['name'] for a in pack['audio']],['briefing-01_261112.m4a'])
        self.assertTrue(any(f['href']==(folder/'events.ics').as_uri() for f in pack['files']))

    def test_observability_failure_does_not_fail_collection(self):
        with patch('briefing.browser.export_status',side_effect=OSError('Fixture disk error')),patch('sys.stderr'):
            self.assertIsNone(refresh(self.state,self.config))

    def test_scheduled_failure_before_run_creation_is_visible(self):
        from briefing.settings import today
        write_json(self.state.directory/'automation'/'failed.json',{'kind':'daily','date':today(self.config),'status':'failed',
                   'finished_at':utcnow(),'error':'Mailbox not available'})
        status=export_status(self.state,self.config)
        self.assertEqual(status['status'],'error');self.assertEqual(status['detail'],'Mailbox not available')
