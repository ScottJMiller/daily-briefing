"""Current public-page retrieval and browser-boundary regressions."""
import json
from pathlib import Path
import socket
import tempfile
import unittest
from unittest.mock import patch,MagicMock
from types import SimpleNamespace
from test_source_access import FakeResponse,FakeSession,article_html
from briefing_access.content import extract_content
from briefing_access.fetch import Reader
from briefing_access.outcomes import diagnose
from briefing_access.rendered import allowed_target,render_target,render_public,RenderFailure
from briefing_access.storage import ROOT,read_json,sha256
DNS=[(None,None,None,None,('93.184.216.34',443))]
SHELL='<html><title>Public page</title><body><div id="root"></div><script src="/app.js"></script></body></html>'

class AccessRepairTests(unittest.TestCase):
    def test_shell_challenge_and_shared_file_have_different_outcomes(self):
        shell=extract_content(SHELL,'https://tk.xyz')
        challenge=extract_content('<title>Reddit</title><p>Prove your humanity. Complete the challenge.</p>','https://www.reddit.com/r/example')
        shared=extract_content(SHELL,'https://drive.proton.me/urls/example#private')
        for result,url,cause in [(shell,'https://tk.xyz','javascript_required'),(challenge,'https://www.reddit.com/r/example','human_verification'),(shared,'https://drive.proton.me/urls/example#private','shared_document')]:
            record={**Reader._base(url,url,'original'),**result,'http_status':200}
            self.assertEqual(diagnose(record)['cause'],cause)
            self.assertFalse(diagnose(record)['retryable'])
    def test_a_tutorial_discussing_a_challenge_is_not_a_challenge_page(self):
        result=extract_content(article_html('<p>Complete the challenge by implementing the parser.</p>'),'https://example.org/tutorial')
        self.assertEqual(result['status'],'full_text')
    def test_curl_recovers_an_http_200_shell_and_preserves_attempt(self):
        with tempfile.TemporaryDirectory() as temporary,patch('briefing_access.urls.socket.getaddrinfo',return_value=DNS),patch('briefing_access.fetch.requests.Session',return_value=FakeSession([FakeResponse(SHELL)])),patch('briefing_access.fetch.curl_requests.Session',return_value=FakeSession([FakeResponse(article_html())])),patch('briefing_access.fetch.relative',side_effect=str):
            reader=Reader(Path(temporary));result=reader.fetch('https://example.org/story')
            self.assertEqual(result['status'],'full_text')
            self.assertEqual(result['transport'],'curl_cffi_chrome')
            prior=read_json(result['fallback_from']['record_path'])
            self.assertIn('javascript_shell',prior['flags'])
            self.assertEqual(sha256(Path(result['fallback_from']['record_path']).read_bytes()),result['fallback_from']['record_sha256'])
            self.assertEqual(result,reader.fetch('https://example.org/story'))
    def test_browser_recovers_allowlisted_shell_and_is_cached(self):
        page={'raw':article_html().encode(),'url':'https://tk.xyz','status':200,'redirects':[]}
        with tempfile.TemporaryDirectory() as temporary,patch('briefing_access.urls.socket.getaddrinfo',return_value=DNS),patch('briefing_access.fetch.requests.Session',return_value=FakeSession([FakeResponse(SHELL)])),patch('briefing_access.fetch.curl_requests.Session',return_value=FakeSession([FakeResponse(SHELL)])),patch('briefing_access.fetch.render_public',return_value=page) as browser,patch('briefing_access.fetch.relative',side_effect=str):
            reader=Reader(Path(temporary));result=reader.fetch('https://tk.xyz')
            self.assertEqual((result['status'],result['transport']),('full_text','chromium_public'))
            self.assertTrue(result['rendered_attempted'])
            self.assertTrue(Path(result['html_path']).is_file())
            self.assertTrue(Path(result['rendered_from']['record_path']).is_file())
            self.assertEqual(result,reader.fetch('https://tk.xyz'));browser.assert_called_once()
    def test_nature_redirect_loop_uses_public_target_from_observed_redirects(self):
        record=Reader._base('https://example.org/wrapper','https://example.org/wrapper','original')
        record.update(status='fetch_failed',flags=['read_boundary_failure','redirect_loop'],redirects=[{'from':'https://example.org/wrapper','to':'https://www.nature.com/articles/paper','status':302}])
        self.assertEqual(render_target(record),'https://www.nature.com/articles/paper')
        record['flags'].append('unsafe_url');self.assertIsNone(render_target(record))
    def test_rendering_stays_allowlisted_and_never_enters_a_login_or_private_target(self):
        for url in ['https://www.nature.com/articles/paper','https://tk.xyz/']:
            self.assertTrue(allowed_target(url))
        for url in ['http://127.0.0.1/articles/paper','https://nature.com.evil.org/articles/paper','https://tk.xyz/login','https://medium.com/@writer/post','https://drive.proton.me/urls/private','https://www.nature.com/subscribe']:
            self.assertFalse(allowed_target(url),url)
    def test_failed_browser_boundary_is_not_accepted_or_automatically_repeated(self):
        with tempfile.TemporaryDirectory() as temporary,patch('briefing_access.urls.socket.getaddrinfo',return_value=DNS),patch('briefing_access.fetch.requests.Session',return_value=FakeSession([FakeResponse(SHELL)])),patch('briefing_access.fetch.curl_requests.Session',return_value=FakeSession([FakeResponse(SHELL)])),patch('briefing_access.fetch.render_public',side_effect=RenderFailure('unsafe_url')) as browser,patch('briefing_access.fetch.relative',side_effect=str):
            reader=Reader(Path(temporary));result=reader.fetch('https://tk.xyz')
            self.assertEqual(result['status'],'fetch_failed');self.assertFalse(result['access_outcome']['retryable'])
            self.assertEqual(result,reader.fetch('https://tk.xyz'));browser.assert_called_once()
    def test_dns_failure_remains_transient_after_bounded_transport_attempts(self):
        with tempfile.TemporaryDirectory() as temporary,patch('briefing_access.urls.socket.getaddrinfo',side_effect=socket.gaierror('DNS unavailable')),patch('briefing_access.fetch.relative',side_effect=str):
            result=Reader(Path(temporary)).fetch('https://example.org/story')
            self.assertEqual(result['access_outcome']['cause'],'transient_network')
            self.assertTrue(result['access_outcome']['retryable'])
    def test_cached_medium_feed_does_not_get_html_reextraction(self):
        xml='<rss><channel><title>Author</title></channel></rss>'
        with tempfile.TemporaryDirectory() as temporary,patch('briefing_access.urls.socket.getaddrinfo',return_value=DNS),patch('briefing_access.fetch.requests.Session',return_value=FakeSession([FakeResponse(xml,content_type='application/rss+xml')])),patch('briefing_access.fetch.relative',side_effect=str):
            reader=Reader(Path(temporary));first=reader.fetch('https://medium.com/feed/@example');second=reader.fetch('https://medium.com/feed/@example')
            self.assertIn('medium_rss_feed',first['flags']);self.assertEqual(first,second)


class BrowserBoundaryTests(unittest.TestCase):
    def run_browser(self,requests,max_bytes=4096):
        manager=MagicMock();browser=manager.__enter__.return_value.chromium.launch.return_value
        context=browser.new_context.return_value;page=context.new_page.return_value
        page.url='https://tk.xyz/';page.content.return_value='<article>Public description.</article>'
        routes=[]
        def navigate(*args,**kwargs):
            handler=context.route.call_args.args[1]
            for url,method,resource,body in requests:
                route=MagicMock();route.request=SimpleNamespace(url=url,method=method,resource_type=resource,
                    frame=page.main_frame,is_navigation_request=lambda r=resource:r=='document')
                response=route.fetch.return_value;response.headers={'content-type':'text/html'}
                response.body.return_value=body;response.status=200
                routes.append(route);handler(route)
            return SimpleNamespace(status=200)
        page.goto.side_effect=navigate
        with patch('playwright.sync_api.sync_playwright',return_value=manager),patch('briefing_access.urls.socket.getaddrinfo',return_value=DNS):
            result=render_public('https://tk.xyz',max_bytes=max_bytes)
        return result,routes
    def test_root_slash_normalization_and_blocked_resources_do_not_consume_network_budget(self):
        requests=[('https://tk.xyz/','GET','document',b'public')]
        requests += [('https://tk.xyz/asset','GET','image',b'image')]*200
        result,routes=self.run_browser(requests)
        self.assertEqual(result['requests'],1)
        self.assertTrue(all(not r.fetch.called for r in routes[1:]))
        self.assertEqual(routes[0].fetch.call_args.kwargs['max_redirects'],0)
    def test_private_redirect_is_blocked_before_any_fetch(self):
        with self.assertRaisesRegex(RenderFailure,'unsafe_url'):
            self.run_browser([('http://127.0.0.1/private','GET','document',b'private')])
    def test_post_and_pdf_requests_are_never_sent(self):
        _,routes=self.run_browser([('https://tk.xyz/','GET','document',b'public'),
            ('https://tk.xyz/write','POST','fetch',b'write'),('https://tk.xyz/file.pdf','GET','fetch',b'pdf')])
        self.assertTrue(all(not r.fetch.called for r in routes[1:]))
    def test_oversized_document_cannot_become_a_rendered_capture(self):
        with self.assertRaisesRegex(RenderFailure,'capture_limit'):
            self.run_browser([('https://tk.xyz/','GET','document',b'x'*5000)])

