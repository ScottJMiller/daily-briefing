"""Global publisher policy: stop fetching, preserve newsletter coverage."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from briefing_access.fetch import Reader
from briefing_access.reading_rules import annotate_access,apply_item_rules,paywall_reason
from briefing_access.storage import write_json
from test_phase2_access import FakeResponse,FakeSession


class ReadingRulesTests(unittest.TestCase):
    def test_domain_policy_uses_hostname_boundaries(self):
        self.assertTrue(paywall_reason('https://www.reuters.com/article'))
        self.assertTrue(paywall_reason('https://www.wsj.com/article'))
        self.assertFalse(paywall_reason('https://wsj.com.example.org/article'))
        self.assertFalse(paywall_reason('https://example.org/wsj.com/article'))

    def test_known_paywall_does_not_request_even_on_refresh_or_curl_retry(self):
        with tempfile.TemporaryDirectory() as directory,patch('briefing_access.fetch.requests.Session') as ordinary,patch('briefing_access.fetch.curl_requests.Session') as chrome:
            reader=Reader(Path(directory)/'access',force=True)
            first=reader.fetch('https://www.reuters.com/article',title='Headline from email')
            second=reader.retry_curl('https://www.reuters.com/article')
            ordinary.assert_not_called();chrome.assert_not_called()
        self.assertIsNone(first['attempted_at'])
        self.assertEqual(first['status'],'unavailable')
        self.assertEqual(second['reading_policy']['summary_scope'],'newsletter_only')

    def test_redirect_to_paywall_stops_before_publisher_and_stays_cached(self):
        session=FakeSession([FakeResponse('',302,'https://www.wsj.com/article')])
        with tempfile.TemporaryDirectory() as directory,patch('briefing_access.urls.socket.getaddrinfo',return_value=[(None,None,None,None,('93.184.216.34',443))]),patch('briefing_access.fetch.requests.Session',return_value=session),patch('briefing_access.fetch.curl_requests.Session') as chrome:
            reader=Reader(Path(directory)/'access',force=True)
            first=reader.fetch('https://example.org/wrapper')
            reader.fetch('https://example.org/wrapper')
            self.assertEqual(len(session.calls),1)
            chrome.assert_not_called()
        self.assertEqual(first['status'],'unavailable')
        self.assertEqual(first['resolved_url'],'https://example.org/wrapper')
        self.assertEqual(first['http_status'],302)

    def test_observed_gate_is_not_retried_at_an_unknown_publisher(self):
        with tempfile.TemporaryDirectory() as directory,patch('briefing_access.fetch.requests.Session') as ordinary,patch('briefing_access.fetch.curl_requests.Session') as chrome:
            reader=Reader(Path(directory)/'access',force=True)
            old=reader._base('https://example.org/story','https://example.org/story','original')
            old.update(status='login_required',flags=['reading_gate'],reason='Observed reading gate')
            write_json(reader.cache_path(old['original_url']),old)
            result=reader.fetch(old['original_url'])
            ordinary.assert_not_called();chrome.assert_not_called()
            self.assertEqual(result['status'],'login_required')
            self.assertEqual(result['reading_policy']['retry_policy'],'do_not_retry')

    def test_paywall_restores_email_item_but_keeps_advertisement_omitted(self):
        messages={'example':{'links':[{'anchor_id':'L1','url':'https://www.wsj.com/story'},{'anchor_id':'L2','url':'https://example.org/ad'}], 'inventory_items':[{'kind':'article','anchor_ids':['L1'],'details':{'editorial_action':'omit'}},{'kind':'article','anchor_ids':['L2'],'details':{'editorial_action':'omit'}}]}}
        blocked=Reader._base('https://www.wsj.com/story','https://www.wsj.com/story','original')
        ad=Reader._base('https://example.org/ad','https://example.org/ad','original')
        apply_item_rules(messages,{blocked['original_url']:annotate_access(blocked),ad['original_url']:ad})
        items=messages['example']['inventory_items']
        self.assertEqual(items[0]['details']['editorial_action'],'include')
        self.assertEqual(items[0]['details']['summary_scope'],'newsletter_only')
        self.assertEqual(items[1]['details']['editorial_action'],'omit')

if __name__=='__main__':unittest.main()
