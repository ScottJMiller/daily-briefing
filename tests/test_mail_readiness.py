"""Scheduled fresh-mail checks, fixed retries and the final nonempty-mail fallback."""
from datetime import datetime
from zoneinfo import ZoneInfo
from unittest.mock import patch
from support import SourceCase,email_bytes
from briefing.automation import scheduled_job,unit_files
from briefing.collect import store_message

DAY='2026-11-12'


class MailReadinessTests(SourceCase):
    def setUp(self):
        super().setUp()
        self.config.update(scheduled_job_enabled=True,mailbox=self.mbox([]),
            source_library={'start_date':'2026-11-10'},
            mail_readiness={'expected_newsletters':['TLDR','The Code','AlphaSignal'],'minimum_expected':2,'retry_times':['11:30','12:30']})
        self.state.set('initial_since','2026-11-10T00:00:00-05:00')
    def time(self,clock,day=DAY):
        return datetime.fromisoformat(day+'T'+clock+':00').replace(tzinfo=ZoneInfo('America/New_York'))
    def add(self,name,identifier,day=DAY,received=None):
        source=next(s for s in self.sources if s['name']==name)
        stamp=datetime.fromisoformat(day+'T09:00:00').replace(tzinfo=ZoneInfo('America/New_York')).strftime('%a, %d %b %Y %H:%M:%S %z')
        raw=email_bytes(identifier,stamp).replace(b'KDnuggets <editor1@kdnuggets.com>',(name+' <'+source['sender_addresses'][0]+'>').encode())
        if received:raw=('Received: from test.example; '+received+'\n').encode()+raw
        return store_message(self.state,raw,self.sources)
    def execute(self,clock):
        return scheduled_job(self.state,self.config,now=self.time(clock))
    def worker(self):
        return patch('briefing.source_pipeline.run',return_value=({'status':'succeeded','model_calls':0},None))
    def test_stale_mail_waits_at_1030_and_1130_then_runs_at_1230(self):
        self.add('The Code','old-code','2026-11-11');self.add('AlphaSignal','old-alpha','2026-11-11')
        with self.worker() as worker:
            first=self.execute('10:30');second=self.execute('11:30')
            worker.assert_not_called()
            self.assertEqual(first['status'],'waiting_for_mail');self.assertEqual(second['status'],'waiting_for_mail')
            self.assertEqual(first['readiness']['same_day_messages'],0)
            self.assertEqual(first['next_check'],'2026-11-12T11:30:00-05:00')
            self.assertEqual(second['next_check'],'2026-11-12T12:30:00-05:00')
            final=self.execute('12:30')
            self.assertEqual(final['status'],'succeeded');self.assertTrue(final['deadline_fallback']);worker.assert_called_once()
    def test_sync_at_1045_is_collected_at_1130_and_later_trigger_skips(self):
        with self.worker() as worker:
            self.assertEqual(self.execute('10:30')['status'],'waiting_for_mail')
            # New bytes are appended to the local mbox after the first check.
            import mailbox
            box=mailbox.mbox(self.config['mailbox'])
            for name,identifier in [('The Code','code'),('AlphaSignal','alpha')]:
                source=next(s for s in self.sources if s['name']==name)
                box.add(email_bytes(identifier,'Thu, 12 Nov 2026 09:00:00 -0500').replace(b'KDnuggets <editor1@kdnuggets.com>',(name+' <'+source['sender_addresses'][0]+'>').encode()))
            box.flush();box.close()
            self.assertEqual(self.execute('10:45')['status'],'already_checked');worker.assert_not_called()
            report=self.execute('11:30');self.assertEqual(report['status'],'succeeded')
            self.assertEqual(report['readiness']['present_expected'],['AlphaSignal','The Code'])
            self.assertEqual(self.execute('12:30')['status'],'already_attempted_today');worker.assert_called_once()
    def test_no_eligible_mail_skips_final_attempt_without_building(self):
        with self.worker() as worker:
            for clock in ['10:30','11:30']:self.assertEqual(self.execute(clock)['status'],'waiting_for_mail')
            self.assertEqual(self.execute('12:30')['status'],'skipped_no_mail')
            self.assertEqual(self.execute('12:45')['status'],'already_attempted_today');worker.assert_not_called()
        self.assertIsNone(self.state.get('source_pack:'+DAY))
    def test_two_distinct_expected_newsletters_allow_first_run(self):
        self.add('The Code','code');self.add('AlphaSignal','alpha')
        with self.worker() as worker:
            self.assertEqual(self.execute('10:30')['status'],'succeeded');worker.assert_called_once()
            self.assertEqual(self.execute('11:30')['status'],'already_attempted_today')
    def test_duplicate_newsletter_and_other_senders_do_not_meet_expected_quorum(self):
        self.add('The Code','code-one');self.add('The Code','code-two');self.add('Medium Daily Digest','medium')
        with self.worker() as worker:
            report=self.execute('10:30');self.assertEqual(report['status'],'waiting_for_mail')
            self.assertEqual(report['readiness']['same_day_messages'],3)
            self.assertEqual(report['readiness']['present_expected'],['The Code']);worker.assert_not_called()
    def test_received_date_takes_priority_over_sent_date_and_uses_new_york(self):
        # A server timestamp after midnight UTC can still be yesterday locally.
        self.add('The Code','utc-code',received='Thu, 12 Nov 2026 02:00:00 +0000')
        self.add('AlphaSignal','utc-alpha',received='Thu, 12 Nov 2026 02:00:00 +0000')
        with self.worker() as worker:
            report=self.execute('10:30');self.assertEqual(report['status'],'waiting_for_mail')
            self.assertEqual(report['readiness']['same_day_messages'],0);worker.assert_not_called()
    def test_already_processed_mail_does_not_create_an_empty_pack(self):
        for name,key in [('The Code','code'),('AlphaSignal','alpha')]:
            identifier=self.add(name,key);self.state.set('source_pack:message:'+identifier,'2026-11-11')
        with self.worker() as worker:
            self.assertEqual(self.execute('12:30')['status'],'skipped_no_mail');worker.assert_not_called()
    def test_late_machine_resume_uses_final_fallback_without_replaying_checks(self):
        self.add('Medium Daily Digest','medium','2026-11-11')
        with self.worker() as worker:
            report=self.execute('14:00');self.assertEqual(report['status'],'succeeded')
            self.assertTrue(report['deadline_fallback']);self.assertEqual(len(self.state.get('automation:daily')['checks']),1)
            worker.assert_called_once()
    def test_before_first_time_does_not_collect_and_tomorrow_is_independent(self):
        with self.worker() as worker,patch('briefing.collect.collect',side_effect=AssertionError('Too early')):
            self.assertEqual(self.execute('10:29')['status'],'not_due');worker.assert_not_called()
        self.state.set('automation:daily',{'date':'2026-11-11','status':'succeeded'})
        self.assertEqual(self.execute('10:30')['status'],'waiting_for_mail')
    def test_preflight_error_does_not_block_next_check(self):
        with patch('briefing.collect.collect',side_effect=OSError('Mailbox temporarily unavailable')):
            self.assertEqual(self.execute('10:30')['status'],'failed')
        self.add('The Code','code');self.add('AlphaSignal','alpha')
        with self.worker() as worker:
            self.assertEqual(self.execute('11:30')['status'],'succeeded');worker.assert_called_once()
    def test_timer_has_all_three_wall_clock_checks_and_remains_dst_aware(self):
        timer=unit_files(self.config)['daily-briefing-daily.timer']
        for clock in ['10:30','11:30','12:30']:self.assertIn('OnCalendar=*-*-* '+clock+':00 America/New_York',timer)
        self.assertEqual(timer.count('OnCalendar='),3)
    def test_install_releases_writer_lock_before_systemd_can_start_catchup(self):
        from briefing.automation import install_schedule
        from briefing_access.storage import write_json
        from types import SimpleNamespace
        write_json(self.root/'config/briefing.json',{'scheduled_job_enabled':False})
        write_json(self.root/'config/sources.json',{'sources':self.sources})
        activations=[]
        def command(args,**kwargs):
            if args[:3]==['systemctl','--user','daemon-reload'] or args[:3]==['systemctl','--user','enable']:
                with self.state.locked():activations.append(args[2])
            return SimpleNamespace(returncode=0,stdout='',stderr='')
        with patch('briefing.automation.ROOT',self.root),patch('briefing.automation.Path.home',return_value=self.root/'home'),patch('briefing.automation.subprocess.run',side_effect=command),patch('briefing.automation.schedule_status',return_value={'daily':{'active':True}}):
            install_schedule(self.state,self.config)
        self.assertEqual(activations,['daemon-reload','enable'])
