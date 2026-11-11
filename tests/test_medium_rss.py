"""Medium author-feed selection, output scope, and retrieval integration."""

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from defusedxml.common import DefusedXmlException
from jsonschema import Draft202012Validator, FormatChecker

from briefing_access.fetch import Reader
from briefing_access.medium import author_feed, parse_feed, select_article
from briefing_access.storage import ROOT, read_json, sha256
from test_source_access import FakeResponse, FakeSession

URL = 'https://medium.com/@writer/a-precise-title-123456abcdef?source=newsletter'
TITLE = 'A Precise Title'


def entry(title=TITLE, url=URL, body='<p>Feed body with <strong>detail</strong>.</p>', description='', encoded=True):
    return '<item><title>'+title+'</title><link>'+url.replace('&','&amp;')+'</link><dc:creator>A Writer</dc:creator><pubDate>Fri, 30 Oct 2026 08:00:00 GMT</pubDate>'+ ('<content:encoded><![CDATA['+body+']]></content:encoded>' if encoded else '')+'<description><![CDATA['+description+']]></description></item>'


def feed(*items):
    return ('<rss version="2.0" xmlns:content="http://purl.org/rss/1.0/modules/content/" xmlns:dc="http://purl.org/dc/elements/1.1/"><channel><title>Writer feed</title>'+''.join(items)+'</channel></rss>').encode()


class SelectionTests(unittest.TestCase):
    def test_author_feed_drops_article_and_query(self):
        self.assertEqual(author_feed(URL),'https://medium.com/feed/@writer')
        self.assertIsNone(author_feed('https://medium.com/publication/story-123456abcdef'))
        self.assertIsNone(author_feed('https://medium.com.evil.example/@writer/story-123456abcdef'))

    def test_content_encoded_wins_over_snippet_without_length_threshold(self):
        selected=select_article(feed(entry(description='<p class="medium-feed-snippet">Snippet.</p>')),URL,TITLE)
        self.assertEqual(selected['content_field'],'content_encoded')
        self.assertIn('Feed body',selected['text'])
        self.assertNotIn('Snippet',selected['text'])
        self.assertEqual(selected['authors'],['A Writer'])

    def test_missing_encoded_returns_only_matched_snippet(self):
        selected=select_article(feed(entry(encoded=False,description='<p>Exclude me</p><p class="other medium-feed-snippet">Correct <b>snippet</b>.</p><p>Exclude me too</p>')),URL,TITLE)
        self.assertEqual(selected['content_field'],'medium_feed_snippet')
        self.assertIn('snippet',selected['text'])
        self.assertNotIn('Exclude',selected['text'])

    def test_empty_encoded_falls_back_to_snippet(self):
        selected=select_article(feed(entry(body='',description='<p class="medium-feed-snippet">Only a snippet</p>')),URL,TITLE)
        self.assertEqual(selected['content_field'],'medium_feed_snippet')

    def test_missing_title_does_not_return_another_posts_body(self):
        selected=select_article(feed(entry(title='Different title',url='https://medium.com/@writer/other-999999999999')),URL,TITLE)
        self.assertEqual(selected['content_field'],'title_only')
        self.assertEqual(selected['title'],TITLE)
        self.assertEqual(selected['text'],'')

    def test_same_title_with_wrong_post_id_is_not_selected(self):
        selected=select_article(feed(entry(url='https://medium.com/@writer/a-precise-title-999999999999')),URL,TITLE)
        self.assertEqual(selected['match'],'no_match')

    def test_ellipsis_allows_prefix_but_other_prefixes_do_not(self):
        self.assertEqual(select_article(feed(entry()),URL,'A Precise…')['match'],'title_prefix')
        self.assertEqual(select_article(feed(entry()),URL,'A Precise')['match'],'no_match')

    def test_duplicate_matching_entries_are_not_guessed(self):
        self.assertEqual(select_article(feed(entry(),entry()),URL,TITLE)['match'],'ambiguous')

    def test_missing_body_and_snippet_returns_title_only(self):
        selected=select_article(feed(entry(encoded=False,description='<p>Unclassified description</p>')),URL,TITLE)
        self.assertEqual(selected['content_field'],'title_only')
        self.assertEqual(selected['text'],'')

    def test_xml_entities_are_not_expanded(self):
        with self.assertRaises(DefusedXmlException):
            parse_feed(b'<!DOCTYPE rss [<!ENTITY x "secret">]><rss><channel><title>&x;</title></channel></rss>')

    def test_non_rss_document_is_rejected(self):
        with self.assertRaises(ValueError):
            parse_feed(b'<html><body>Not a feed</body></html>')


class RetrievalTests(unittest.TestCase):
    def test_http_200_security_page_gets_feed_fallback(self):
        primary=FakeSession([FakeResponse('<title>Just a moment...</title><p>Enable JavaScript and cookies to continue</p>',200)])
        fallback=FakeSession([FakeResponse(feed(entry(body='<p>✓</p>')),content_type='application/rss+xml')])
        with tempfile.TemporaryDirectory() as temporary,patch('briefing_access.urls.socket.getaddrinfo',return_value=[(None,None,None,None,('93.184.216.34',443))]),patch('briefing_access.fetch.requests.Session',return_value=primary),patch('briefing_access.fetch.curl_requests.Session',return_value=fallback),patch('briefing_access.fetch.relative',side_effect=lambda p:str(p)):
            result=Reader(Path(temporary)/'access').fetch(URL,title=TITLE)
            self.assertEqual(result['status'],'full_text')
            self.assertEqual(result['transport'],'curl_cffi_chrome')
            self.assertEqual(result['word_count'],0)
            # RSS field scope must work even for a nonempty, non-word body.
            shape=read_json(ROOT/'schemas/source-access.schema.json')
            Draft202012Validator({'$ref':'#/$defs/access','$defs':shape['$defs']},format_checker=FormatChecker()).validate({**result,'html_path':'evaluation/private/body.html.txt','text_path':'evaluation/private/body.txt','rss':{**result['rss'],'feed_record_path':'evaluation/private/feed.json'}})
            feed_record=read_json(result['rss']['feed_record_path'])
            self.assertIn('fallback_from',feed_record)

    def test_shared_feed_fetched_once_even_during_force_refresh(self):
        other='https://medium.com/@writer/another-abcdef123456'
        session=FakeSession([FakeResponse(feed(entry(),entry(title='Another',url=other)),content_type='application/rss+xml')])
        with tempfile.TemporaryDirectory() as temporary,patch('briefing_access.urls.socket.getaddrinfo',return_value=[(None,None,None,None,('93.184.216.34',443))]),patch('briefing_access.fetch.requests.Session',return_value=session),patch('briefing_access.fetch.curl_requests.Session') as fallback,patch('briefing_access.fetch.relative',side_effect=lambda p:str(p)):
            reader=Reader(Path(temporary)/'access',force=True)
            results=reader.fetch_many([URL,other],titles={URL:TITLE,other:'Another'})
            self.assertEqual(len(session.calls),1)
            self.assertEqual({r['status'] for r in results.values()},{'full_text'})
            for result in results.values():
                rss=result['rss'];raw=Path(rss['feed_record_path']).read_bytes()
                self.assertEqual(sha256(raw),rss['feed_record_sha256'])
                self.assertTrue(Path(read_json(rss['feed_record_path'])['html_path']).name.endswith('.xml.txt'))
            fallback.assert_not_called()

    def test_unavailable_feed_returns_title_without_reusing_browser_cookie_data(self):
        primary=FakeSession([FakeResponse('Sorry, you have been blocked',403)])
        fallback=FakeSession([FakeResponse('Sorry, you have been blocked',403)])
        with tempfile.TemporaryDirectory() as temporary,patch('briefing_access.urls.socket.getaddrinfo',return_value=[(None,None,None,None,('93.184.216.34',443))]),patch('briefing_access.fetch.requests.Session',return_value=primary),patch('briefing_access.fetch.curl_requests.Session',return_value=fallback),patch('briefing_access.fetch.relative',side_effect=lambda p:str(p)):
            reader=Reader(Path(temporary)/'access')
            result=reader.fetch(URL,title=TITLE)
            self.assertEqual(result['status'],'title_only')
            self.assertEqual(result['rss']['match'],'feed_unavailable')
            self.assertEqual(Path(result['text_path']).read_text(),TITLE)
            self.assertEqual(result,reader.fetch(URL,title=TITLE))
            self.assertEqual(len(primary.calls),1)
            self.assertEqual(len(fallback.calls),1)
            self.assertIn('Site security',result['reason'])


if __name__ == '__main__':
    unittest.main()
