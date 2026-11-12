"""Calendar interoperability: exact schedules, timezone conversion and safe text."""
from datetime import datetime,timezone
import json
import unittest

from briefing.calendar_export import render,parse
from briefing.source_pack import publish
from briefing.source_pipeline import open_catalog
from briefing_access.storage import ROOT,read_json
from support import SourceCase


def entry(title='Fixture event',source='source-one',body='Original description.',**event):
    return '\n## '+title+'\n\nSource ID: '+source+'\n\n'+body+'\n\nOriginal structured schedule metadata:\n```json\n'+json.dumps({'title':title,**event})+'\n```\n'


def unfolded(text):return text.replace('\r\n ','')


class CalendarTests(unittest.TestCase):
    def test_utc_conversion_escape_folding_and_no_invented_end(self):
        text,report=render(entry(title='AI, agents; café 🧠',body=('é '*150)+'\nA second line.',starts_at='2026-11-20T10:00:00-08:00',venue='Room, One; North',registration_url='https://example.com/register'))
        value=unfolded(text);self.assertIn('DTSTART:20261120T180000Z',value);self.assertNotIn('DTEND',value)
        self.assertIn('SUMMARY:AI\\, agents\\; café 🧠',value);self.assertIn('LOCATION:Room\\, One\\; North',value)
        self.assertIn('\\nA second line.',value);self.assertTrue(all(len(line.encode())<=75 for line in text.split('\r\n')))
        self.assertEqual(report['exported'],1);self.assertNotIn('VALARM',text);self.assertNotIn('ATTENDEE',text)

    def test_duplicate_tracking_variants_share_stable_uid_and_all_day_end_is_exclusive(self):
        event={'starts_at':'2027-03-08','ends_at':'2027-03-10','venue':'Conference hall'}
        first=entry(**event,registration_url='https://example.com?utm_source=a')
        second=entry(source='source-two',**event,registration_url='https://example.com?utm_source=b')
        text,report=render(first+second);self.assertEqual(text.count('BEGIN:VEVENT'),1);self.assertEqual(len(report['duplicates']),1)
        self.assertIn('DTSTART;VALUE=DATE:20270308',text);self.assertIn('DTEND;VALUE=DATE:20270311',text)
        older,_=render(first,datetime(2026,11,1,tzinfo=timezone.utc));later,_=render(second)
        uid=lambda s:next(line for line in s.splitlines() if line.startswith('UID:'))
        self.assertEqual(uid(older),uid(later));self.assertIn('source-two',unfolded(text))

    def test_missing_ambiguous_invalid_and_replay_dates_are_reported_without_guessing(self):
        text='\n## Replay\n\nAn on-demand recording.\n'
        text+=entry(title='No date')+entry(title='Ambiguous',starts_at='2026-11-20T10:00:00')
        text+=entry(title='Bad end',starts_at='2026-11-20T10:00:00Z',ends_at='2026-11-19T10:00:00Z')
        calendar,report=render(text);self.assertEqual(report['exported'],0);self.assertEqual(len(report['skipped']),4)
        self.assertNotIn('BEGIN:VEVENT',calendar)

    def test_past_dates_preserved_and_text_cannot_inject_calendar_properties(self):
        text,report=render(entry(title='Past\nBEGIN:VEVENT',body='Text\nEND:VEVENT',starts_at='2020-01-01T10:00:00Z'))
        self.assertEqual(text.count('\r\nBEGIN:VEVENT\r\n'),1);self.assertIn('DTSTART:20200101T100000Z',text)
        self.assertEqual(report['exported'],1)


class CalendarPublicationTests(SourceCase):
    def test_daily_pack_publishes_calendar_report_and_links_atomically(self):
        catalog=open_catalog(self.config)
        try:
            event=catalog.ingest('event','Join the original event.',{'title':'A workshop','scope':'captured_text','kind':'event',
                'event':{'title':'A workshop','starts_at':'2026-11-20T12:00:00-05:00'},'urls':[]}, {'date':'2026-11-12'})
            result=publish(catalog,'2026-11-12',[event],[],{},self.config['exports'],{'background_documents':0,'maximum_pack_words':10000,'maximum_pack_characters':50000},make_visuals=False)
            self.assertIn('DTSTART:20261120T170000Z',(ROOT/result['events_calendar']).read_text())
            self.assertEqual(read_json(ROOT/result['events_calendar_report'])['exported'],1)
            self.assertIn('events.ics',(ROOT/result['index']).read_text())
            again=publish(catalog,'2026-11-12',[event],[],{},self.config['exports'],{'background_documents':0,'maximum_pack_words':10000,'maximum_pack_characters':50000},make_visuals=False)
            self.assertTrue(again['unchanged']);self.assertEqual(again['events_calendar'],result['events_calendar'])
        finally:catalog.close()
