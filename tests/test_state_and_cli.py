"""Collection storage compatibility and supported command/scheduler boundaries."""
import copy
import json
from unittest.mock import patch
from support import SourceCase,email_bytes
from briefing.__main__ import parser,main
from briefing.automation import scheduled_job
from briefing.collect import store_message
from briefing.store import State


class StateAndCommandTests(SourceCase):
    def test_existing_history_and_settings_survive_collection_and_reopening(self):
        historic={'id':'historic-note','owner':'user','body_markdown':'Do not alter my historical note.'}
        with self.state.db:self.state.db.execute('INSERT INTO records VALUES (?,?,?)',(historic['id'],'notes',json.dumps(historic)))
        self.state.set('automation:daily',{'date':'2026-11-10','status':'superseded'})
        message=store_message(self.state,email_bytes(),self.sources)
        self.assertEqual(self.state.records('notes'),[historic])
        self.assertEqual(len(self.state.records('messages')),1)
        reopened=State(self.state.directory)
        try:
            self.assertEqual(reopened.records('notes'),[historic])
            self.assertEqual(reopened.get('automation:daily')['status'],'superseded')
            self.assertEqual(reopened.records('messages')[0]['id'],message)
        finally:reopened.db.close()
    def test_conflicting_message_identity_rolls_back_registry_updates(self):
        store_message(self.state,email_bytes(),self.sources)
        message=copy.deepcopy(self.state.records('messages')[0]);message['id']='68f36765-f29a-45d0-b3da-f7efb64c7ce1'
        sources=copy.deepcopy(self.sources);sources[0]['name']='Must roll back'
        with self.state.db:self.state.db.execute('INSERT INTO records VALUES (?,?,?)',(message['id'],'notes','{}'))
        before=self.state.records('sources')
        with self.assertRaisesRegex(ValueError,'entity type'):
            self.state.apply({'schema_version':'1.0.0','bundle_kind':'export','sources':sources,'messages':[message]},'bad-checkpoint')
        self.assertEqual(self.state.records('sources'),before)
        self.assertIsNone(self.state.db.execute('SELECT 1 FROM checkpoints WHERE run=?',('bad-checkpoint',)).fetchone())
    def test_cli_has_no_retired_execution_paths(self):
        choices=next(a.choices for a in parser()._actions if getattr(a,'choices',None))
        self.assertEqual(set(choices),{'run','build','sources','search','status','browser','calendar','today','schedule','scheduled'})
        with patch.dict('sys.modules',{'briefing_eval':None,'briefing.client':None,'briefing.audio':None,'briefing.web':None}),patch('builtins.print'):
            self.assertEqual(main(['--state',str(self.root.relative_to(__import__('briefing_access.storage',fromlist=['ROOT']).ROOT)),'status']),0)
    def test_same_day_scheduler_guard_prevents_work_after_cleanup(self):
        from briefing.settings import today
        self.state.set('automation:daily',{'date':today(self.config),'status':'superseded'})
        self.config['scheduled_job_enabled']=True
        with patch('briefing.source_pipeline.run',side_effect=AssertionError('No repeated work')):
            self.assertEqual(scheduled_job(self.state,self.config)['status'],'already_attempted_today')
