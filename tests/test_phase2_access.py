"""Offline source-reader regressions; these tests make no live network requests."""

from email.message import EmailMessage
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from briefing_access import fetch
from briefing_access.content import extract_content
from briefing_access.mail import identify_source, inspect_mailbox, normalize_message, stable_mailbox_copy
from briefing_access.review import escaped, render_review, text_fence, web_link
from briefing_access.storage import ROOT, PRIVATE, read_json, sha256, write_json
from briefing_access.urls import UnsafeURL, action_url, clean_url, direct_destination, validate_url


def raw_email(message_id="<fixture@example.org>", status="0000"):
    message = EmailMessage()
    message["From"] = "Example <sender@example.org>"
    message["Subject"] = "An encoded subject ✓"
    message["Date"] = "Thu, 29 Oct 2026 12:00:00 -0400"
    if message_id:
        message["Message-ID"] = message_id
    message["X-Mozilla-Status"] = status
    message.set_content("Plain fallback https://example.org/fallback")
    message.add_alternative('<html><head><style>bad</style></head><body><h1>News</h1><p>Read <a href="https://example.org/story?token=a%2Bb">this story</a>.</p><script>doNotRun()</script></body></html>', subtype="html")
    return message.as_bytes()


def article_html(gate=""):
    paragraphs = "".join(f"<p>Experiment {i} explains memory usage, streaming records, measured results, practical applications, and limitations with a distinct example.</p>" for i in range(30))
    return f'<html><head><title>Streaming JSON records</title><meta property="og:type" content="article"><meta name="author" content="Example Author"></head><body><article><h1>Streaming JSON records</h1>{paragraphs}</article>{gate}</body></html>'


class FakeResponse:
    def __init__(self, body, status=200, location=None, content_type="text/html"):
        self.body = body.encode() if isinstance(body,str) else body
        self.status_code = status
        self.headers = {"Content-Type":content_type}
        if location:
            self.headers["Location"] = location
        self.is_redirect = status in {301,302,303,307,308}
        self.is_permanent_redirect = status in {301,308}

    def iter_content(self, size=None):
        yield self.body

    def close(self):
        pass


class FakeSession:
    def __init__(self, responses):
        self.responses = iter(responses)
        self.headers = {}
        self.calls = []

    def get(self,url,**kwargs):
        self.calls.append((url,kwargs))
        response = next(self.responses)
        if isinstance(response, Exception):
            raise response
        return response

    def close(self):
        pass


class MailTests(unittest.TestCase):
    def test_html_preferred_mime_decoding_and_link_context(self):
        actual = normalize_message(raw_email(), [])
        self.assertIn("encoded subject ✓",actual["subject"])
        self.assertEqual(actual["links"][0]["url"],"https://example.org/story?token=a%2Bb")
        self.assertIn("this story [L1]",actual["body_text"])
        self.assertNotIn("doNotRun",actual["body_text"])

    def test_plain_mime_destination_is_matched_by_explicit_unique_label(self):
        message=EmailMessage()
        message["From"]="sender@example.org";message["Message-ID"]="<alternative@example.org>"
        message.set_content('[**Read this**](https://example.org/story_(one))\nYou are reading a plain text version. View the post online:\nhttps://example.org/p/copy\n')
        message.add_alternative('<a href="https://link.mail.beehiiv.com/ss/c/encrypted">Read this</a>',subtype="html")
        actual=normalize_message(message.as_bytes(),[])
        alternative=actual["links"][0]["alternative"]
        self.assertEqual(alternative["url"],"https://example.org/story_(one)")
        self.assertEqual(alternative["basis"],"plain_text_mime")
        self.assertEqual(actual["published_copy_url"],"https://example.org/p/copy")

    def test_ambiguous_plain_text_labels_are_not_guessed(self):
        message=EmailMessage()
        message["From"]="sender@example.org"
        message.set_content('[here](https://example.org/one) and [here](https://example.org/two)')
        message.add_alternative('<a href="https://link.mail.beehiiv.com/ss/c/encrypted">here</a>',subtype="html")
        self.assertNotIn("alternative",normalize_message(message.as_bytes(),[])["links"][0])

    def test_message_identity_survives_status_changes_and_reordering(self):
        self.assertEqual(normalize_message(raw_email(status="0000"),[])["id"],normalize_message(raw_email(status="0001"),[])["id"])

    def test_plain_text_only_message_has_inspectable_link_markers(self):
        message=EmailMessage()
        message["From"]="sender@example.org"
        message["Message-ID"]="<plain@example.org>"
        message.set_content("Read https://example.org/story?q=1 for details.")
        actual=normalize_message(message.as_bytes(),[])
        self.assertEqual(actual["links"][0]["url"],"https://example.org/story?q=1")
        self.assertIn("https://example.org/story?q=1 [L1]",actual["body_text"])

    def test_missing_message_id_uses_content_not_transport_status(self):
        a=normalize_message(raw_email(None,"0000"),[])
        b=normalize_message(raw_email(None,"0001"),[])
        self.assertEqual(a["id"],b["id"])
        self.assertEqual(a["identity_basis"],"content_fallback")

    def test_shared_sender_requires_edition_evidence(self):
        sources=read_json(ROOT/"config/sources.json")["sources"]
        sender="dan@tldrnewsletter.com"
        self.assertIsNone(identify_source(sender,"No edition evidence",sources))
        expected={s["name"]:s["id"] for s in sources}
        self.assertEqual(identify_source(sender,"TLDR AI\nHeadlines\nTLDR",sources),expected["TLDR AI"])
        self.assertEqual(identify_source(sender,"TLDR\nBig Tech & Startups",sources),expected["TLDR"])
        self.assertIsNone(identify_source(sender,"TLDR Cloud\n"+"Other body line\n"*50+"TLDR",sources))

    def test_live_mailbox_matching_does_not_depend_on_message_positions(self):
        sources=[{"id":"00000000-0000-4000-8000-000000000001","sender_addresses":["sender@example.org"],"name":"Example"}]
        messages=[raw_email("<first@example.org>"),raw_email("<second@example.org>")]
        manifest={"fixtures":[{"id":normalize_message(raw,sources)["id"],"key":f"sample-{i}","source_id":sources[0]["id"],"raw_sha256":sha256(raw)} for i,raw in enumerate(messages)]}
        with tempfile.TemporaryDirectory() as temporary,patch("briefing_access.mail.PRIVATE",Path(temporary)/"private"):
            source=Path(temporary)/"mailbox"
            identities=[]
            for ordered in (messages,list(reversed(messages))):
                source.write_bytes(b"".join(b"From nobody Thu Oct 29 16:00:00 2026\n"+raw+b"\n" for raw in ordered))
                before=source.read_bytes()
                report=inspect_mailbox(source,manifest,sources)
                identities.append({x["key"] for x in report["found"]})
                self.assertEqual(source.read_bytes(),before)
                self.assertEqual(report["missing_ids"],[])
            self.assertEqual(identities[0],identities[1])

    def test_snapshot_does_not_modify_source_and_removes_temporary_whole_mailbox(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary); source=root/"mailbox"; source.write_bytes(b"original mailbox bytes")
            before=source.read_bytes()
            with stable_mailbox_copy(source,root/"private") as (snapshot,evidence):
                self.assertEqual(snapshot.read_bytes(),before)
                self.assertFalse(evidence["reader_writes_to_source"])
                copy=snapshot
            self.assertFalse(copy.exists())
            self.assertEqual(source.read_bytes(),before)

    def test_changing_mailbox_snapshot_is_rejected_instead_of_publishing_partial_copy(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary); source=root/"mailbox"; source.write_bytes(b"mail")
            with patch("briefing_access.mail.file_signature",side_effect=[(1,2,4,1),(1,2,5,2)]*2):
                with self.assertRaises(RuntimeError):
                    with stable_mailbox_copy(source,root/"private",attempts=2):
                        self.fail("unstable snapshot was published")
            self.assertEqual(list((root/"private").iterdir()),[])


class URLTests(unittest.TestCase):
    def test_tldr_decode_preserves_signed_parameters_and_fragment(self):
        url="https://tracking.tldrnewsletter.com/CL0/https:%2F%2Fexample.org%2Farticle%3Futm_source%3Dtldr%26token%3Da%252Bb%23section/1/tracking"
        direct,method=direct_destination(url)
        self.assertEqual((direct,method),("https://example.org/article?token=a%2Bb#section","decoded"))

    def test_medium_newsletter_tracking_removed_without_dropping_access_key(self):
        url="https://medium.com/@author/story-123456abcdef?source=email-digest&sk=member-access&signature=a%2Fb"
        self.assertEqual(clean_url(url),"https://medium.com/@author/story-123456abcdef?sk=member-access&signature=a%2Fb")
        self.assertEqual(clean_url("https://medium.com/m/signin?source=login-flow"),"https://medium.com/m/signin?source=login-flow")

    def test_opaque_tracking_identifiers_are_not_guessed(self):
        url="https://us.list-manage.com/opaque?e=recipient"
        self.assertEqual(direct_destination(url),(url,"original"))

    def test_action_urls_rejected_before_reading(self):
        for url in ("https://example.org/unsubscribe/secret","https://example.org/unsubscribe.php?x=1","https://example.org/?Action=delete","https://example.org/subscribe?email=x","https://magic.beehiiv.com/v1/one-click?email=x"):
            with self.subTest(url=url),self.assertRaises(UnsafeURL):
                validate_url(url,resolve_dns=False)

    def test_private_addresses_and_credential_urls_rejected(self):
        for url in ("file:///etc/passwd","http://127.0.0.1/story","http://[::1]/story","http://169.254.169.254/metadata","https://localhost/story","https://user:secret@example.org/story","https://example.org:8443/story"):
            with self.subTest(url=url),self.assertRaises(UnsafeURL):
                validate_url(url,resolve_dns=False)


class ContentTests(unittest.TestCase):
    def test_article_text_and_author_are_extracted_without_a_summary(self):
        result=extract_content(article_html(),"https://example.org/story")
        self.assertEqual(result["status"],"full_text")
        self.assertEqual(result["authors"],["Example Author"])
        self.assertNotIn("summary",result)

    def test_visible_paywall_is_not_a_full_read(self):
        result=extract_content(article_html("Subscribe to continue reading"),"https://example.org/story")
        self.assertEqual(result["status"],"login_required")

    def test_member_only_label_is_not_itself_proof_of_a_block(self):
        result=extract_content(article_html("Member-only story"),"https://medium.com/@x/story-123456abcdef",visible_article_text=" ".join("verified rendered article words" for _ in range(100)))
        self.assertEqual(result["status"],"full_text")

    def test_cloudflare_block_is_distinct_from_membership_failure(self):
        result=extract_content("<title>Attention Required!</title><p>Sorry, you have been blocked</p>","https://medium.com/story",status_code=403)
        self.assertEqual(result["status"],"fetch_failed")
        self.assertIn("site_security_block",result["flags"])

    def test_malformed_structured_metadata_does_not_break_reading(self):
        raw=article_html().replace("</head>",'<script type="application/ld+json">{"@graph":null,"@type":null,"headline":42}</script></head>')
        self.assertEqual(extract_content(raw,"https://example.org/story")["status"],"full_text")


class RetrievalTests(unittest.TestCase):
    def reader(self,directory):
        reader=fetch.Reader(Path(directory)/"access")
        reader.medium_status={}
        return reader

    def test_get_only_redirects_cache_and_content_hashes(self):
        session=FakeSession([FakeResponse("",302,"https://example.org/story"),FakeResponse(article_html())])
        with tempfile.TemporaryDirectory() as temporary,patch("briefing_access.urls.socket.getaddrinfo",return_value=[(None,None,None,None,("93.184.216.34",443))]),patch("briefing_access.fetch.requests.Session",return_value=session):
            reader=self.reader(temporary)
            # relative() snapshots are project-relative, so test storage under the repo.
            with patch("briefing_access.fetch.relative",side_effect=lambda p:str(p)):
                result=reader.fetch("https://example.org/redirect")
                cached=reader.fetch("https://example.org/redirect")
            self.assertEqual(result["status"],"full_text")
            self.assertEqual(len(session.calls),2)
            self.assertTrue(all(call[1]["allow_redirects"] is False for call in session.calls))
            self.assertEqual(result["text_sha256"],sha256(Path(result["text_path"]).read_bytes()))
            self.assertEqual(result,cached)

    def test_redirect_to_private_network_is_never_requested(self):
        session=FakeSession([FakeResponse("",302,"http://127.0.0.1/secret")])
        with tempfile.TemporaryDirectory() as temporary,patch("briefing_access.urls.socket.getaddrinfo",return_value=[(None,None,None,None,("93.184.216.34",443))]),patch("briefing_access.fetch.requests.Session",return_value=session):
            result=self.reader(temporary).fetch("https://example.org/redirect")
        self.assertEqual(len(session.calls),1)
        self.assertEqual(result["status"],"fetch_failed")

    def test_supplied_mime_destination_replaces_a_blocked_wrapper_with_evidence(self):
        session=FakeSession([FakeResponse("Sorry, you have been blocked",403),FakeResponse(article_html())])
        evidence={"url":"https://example.org/story","basis":"plain_text_mime","record_id":"00000000-0000-4000-8000-000000000001","source_path":"evaluation/private/message.eml","source_sha256":"a"*64,"locator":"Exact unique label in text/plain"}
        with tempfile.TemporaryDirectory() as temporary,patch("briefing_access.urls.socket.getaddrinfo",return_value=[(None,None,None,None,("93.184.216.34",443))]),patch("briefing_access.fetch.requests.Session",return_value=session),patch("briefing_access.fetch.curl_requests.Session",return_value=FakeSession([FakeResponse("Sorry, you have been blocked",403)])),patch("briefing_access.fetch.relative",side_effect=lambda p:str(p)):
            reader=self.reader(temporary)
            original="https://link.mail.beehiiv.com/ss/c/encrypted"
            self.assertEqual(reader.fetch(original)["status"],"fetch_failed")
            result=reader.fetch(original,evidence)
        self.assertEqual(result["status"],"full_text")
        self.assertEqual(result["resolution_method"],"plain_text_mime")
        self.assertEqual(result["destination_evidence"],evidence)
        self.assertEqual(session.calls[-1][0],"https://example.org/story")

    def test_chrome_fallback_preserves_primary_evidence_redirects_and_cache(self):
        primary=FakeSession([FakeResponse("<title>Just a moment...</title>",403)])
        fallback=FakeSession([FakeResponse("",302,"https://example.org/story"),FakeResponse(article_html())])
        with tempfile.TemporaryDirectory() as temporary,patch("briefing_access.urls.socket.getaddrinfo",return_value=[(None,None,None,None,("93.184.216.34",443))]),patch("briefing_access.fetch.requests.Session",return_value=primary) as ordinary,patch("briefing_access.fetch.curl_requests.Session",return_value=fallback) as chrome,patch("briefing_access.fetch.relative",side_effect=lambda p:str(p)):
            reader=self.reader(temporary)
            result=reader.fetch("https://example.org/wrapper")
            self.assertEqual(result,reader.fetch("https://example.org/wrapper"))
            prior=result["fallback_from"]
            self.assertEqual(sha256(Path(prior["record_path"]).read_bytes()),prior["record_sha256"])
            saved=read_json(prior["record_path"])
            self.assertEqual((saved["http_status"],saved["transport"]),(403,"requests"))
            self.assertTrue(Path(saved["html_path"]).is_file())
        self.assertEqual((result["status"],result["transport"]),("full_text","curl_cffi_chrome"))
        self.assertEqual(result["resolved_url"],"https://example.org/story")
        self.assertEqual(len(result["redirects"]),1)
        self.assertTrue(all(not call[1]["allow_redirects"] for call in fallback.calls))
        ordinary.assert_called_once()
        chrome.assert_called_once_with(impersonate="chrome")

    def test_network_failure_can_recover_with_chrome_fallback(self):
        primary=FakeSession([fetch.requests.ConnectionError("private URL diagnostic")])
        fallback=FakeSession([FakeResponse(article_html())])
        with tempfile.TemporaryDirectory() as temporary,patch("briefing_access.urls.socket.getaddrinfo",return_value=[(None,None,None,None,("93.184.216.34",443))]),patch("briefing_access.fetch.requests.Session",return_value=primary),patch("briefing_access.fetch.curl_requests.Session",return_value=fallback),patch("briefing_access.fetch.relative",side_effect=lambda p:str(p)):
            result=self.reader(temporary).fetch("https://example.org/story")
            prior=read_json(result["fallback_from"]["record_path"])
        self.assertEqual(result["status"],"full_text")
        self.assertIn("http_transport_failure",prior["flags"])
        self.assertNotIn("private URL diagnostic",prior["reason"])

    def test_fallback_rejects_private_redirect_and_does_not_retry_it(self):
        primary=FakeSession([FakeResponse("Blocked",403)])
        fallback=FakeSession([FakeResponse("",302,"http://127.0.0.1/private")])
        with tempfile.TemporaryDirectory() as temporary,patch("briefing_access.urls.socket.getaddrinfo",return_value=[(None,None,None,None,("93.184.216.34",443))]),patch("briefing_access.fetch.requests.Session",return_value=primary),patch("briefing_access.fetch.curl_requests.Session",return_value=fallback) as chrome,patch("briefing_access.fetch.relative",side_effect=lambda p:str(p)):
            result=self.reader(temporary).fetch("https://example.org/story")
        self.assertEqual(result["status"],"fetch_failed")
        self.assertEqual(len(fallback.calls),1)
        self.assertIn("read_boundary_failure",result["flags"])
        chrome.assert_called_once()

    def test_fallback_enforces_capture_limit(self):
        primary=FakeSession([FakeResponse("Blocked",403)])
        fallback=FakeSession([FakeResponse(article_html())])
        with tempfile.TemporaryDirectory() as temporary,patch("briefing_access.urls.socket.getaddrinfo",return_value=[(None,None,None,None,("93.184.216.34",443))]),patch("briefing_access.fetch.requests.Session",return_value=primary),patch("briefing_access.fetch.curl_requests.Session",return_value=fallback),patch("briefing_access.fetch.relative",side_effect=lambda p:str(p)):
            reader=self.reader(temporary);reader.max_bytes=100
            result=reader.fetch("https://example.org/story")
        self.assertEqual(result["status"],"fetch_failed")
        self.assertIn("read_boundary_failure",result["flags"])
        self.assertIsNone(result["html_path"])

    def test_success_reading_gate_not_found_and_limits_do_not_trigger_fallback(self):
        for body,code,budget in ((article_html(),200,100000),(article_html("Subscribe to continue reading"),200,100000),("Not found",404,100000),(article_html(),200,100)):
            with self.subTest(code=code,budget=budget),tempfile.TemporaryDirectory() as temporary,patch("briefing_access.urls.socket.getaddrinfo",return_value=[(None,None,None,None,("93.184.216.34",443))]),patch("briefing_access.fetch.requests.Session",return_value=FakeSession([FakeResponse(body,code)])),patch("briefing_access.fetch.curl_requests.Session") as chrome,patch("briefing_access.fetch.relative",side_effect=lambda p:str(p)):
                reader=self.reader(temporary);reader.max_bytes=budget
                reader.fetch("https://example.org/story")
                chrome.assert_not_called()

    def test_old_failed_cache_can_upgrade_without_refresh(self):
        primary=FakeSession([FakeResponse("Blocked",403)])
        fallback=FakeSession([FakeResponse(article_html())])
        with tempfile.TemporaryDirectory() as temporary,patch("briefing_access.urls.socket.getaddrinfo",return_value=[(None,None,None,None,("93.184.216.34",443))]),patch("briefing_access.fetch.requests.Session",return_value=primary),patch("briefing_access.fetch.curl_requests.Session",return_value=fallback),patch("briefing_access.fetch.relative",side_effect=lambda p:str(p)):
            reader=self.reader(temporary)
            old=reader._base("https://example.org/story","https://example.org/story","original")
            old.update(status="fetch_failed",http_status=403)
            write_json(reader.cache_path(old["original_url"]),old)
            result=reader.fetch(old["original_url"])
        self.assertEqual((result["status"],result["transport"]),("full_text","curl_cffi_chrome"))

    def test_unexpected_extraction_failure_is_an_explicit_incomplete_item(self):
        session=FakeSession([FakeResponse(article_html())])
        with tempfile.TemporaryDirectory() as temporary,patch("briefing_access.urls.socket.getaddrinfo",return_value=[(None,None,None,None,("93.184.216.34",443))]),patch("briefing_access.fetch.requests.Session",return_value=session),patch("briefing_access.fetch.extract_content",side_effect=RuntimeError("malformed page")):
            result=self.reader(temporary).fetch("https://example.org/story")
        self.assertEqual(result["status"],"fetch_failed")
        self.assertIn("RuntimeError",result["reason"])

    def test_explicit_html_fallback_resolves_without_executing_script(self):
        body='<script>location.href="https://evil.example"</script><h1>You\'re being redirected</h1><a href="/explicit">click here</a>'
        with patch("briefing_access.urls.socket.getaddrinfo",return_value=[(None,None,None,None,("93.184.216.34",443))]):
            self.assertEqual(fetch.html_redirect(body,"https://example.org/wrapper"),"https://example.org/explicit")

    def test_ordinary_article_link_is_not_an_implicit_redirect(self):
        self.assertIsNone(fetch.html_redirect('<article>Here is an article. <a href="/other">click here</a></article>',"https://example.org/story"))

    def test_historical_security_block_does_not_defer_medium_rss(self):
        xml='<rss xmlns:content="http://purl.org/rss/1.0/modules/content/"><channel><title>Author</title><item><title>Story</title><link>https://medium.com/@x/story-123456abcdef</link><content:encoded><![CDATA[<p>Actual body.</p>]]></content:encoded></item></channel></rss>'
        session=FakeSession([FakeResponse(xml,content_type="application/rss+xml")])
        with tempfile.TemporaryDirectory() as temporary,patch("briefing_access.urls.socket.getaddrinfo",return_value=[(None,None,None,None,("93.184.216.34",443))]),patch("briefing_access.fetch.requests.Session",return_value=session),patch("briefing_access.fetch.relative",side_effect=lambda p:str(p)):
            reader=self.reader(temporary);reader.medium_status={"status":"blocked_by_site_security"}
            result=reader.fetch("https://medium.com/@x/story-123456abcdef",title="Story")
        self.assertEqual([c[0] for c in session.calls],["https://medium.com/feed/@x"])
        self.assertIsNotNone(result["attempted_at"])
        self.assertEqual(result["status"],"full_text")
        self.assertEqual(result["method"],"medium_rss")


class RenderingTests(unittest.TestCase):
    def test_source_text_cannot_close_its_code_fence(self):
        text="```\n<script>unsafe()</script>\n```"
        fenced=text_fence(text)
        self.assertTrue(fenced.startswith("````text\n"))

    def test_non_web_link_cannot_be_rendered_as_an_executable_target(self):
        self.assertEqual(web_link("javascript:alert(1)"),"—")
        self.assertIn("\\]",escaped("unsafe](javascript:alert(1))"))

    def test_generated_reviews_preserve_separate_user_notes(self):
        manifest_path=ROOT/"evaluation/manifest.json"
        inventory_path=PRIVATE/"phase2/inventory.json"
        if not inventory_path.exists():
            self.skipTest("Local private evaluation inventory is not present.")
        from briefing_access.review import check_inputs
        manifest=read_json(manifest_path)
        normalized=check_inputs(manifest,read_json(inventory_path),read_json(ROOT/"config/sources.json")["sources"])
        access={}
        for message in normalized.values():
            by_anchor={l["anchor_id"]:l for l in message["links"]}
            for item in message["inventory_items"]:
                if item["kind"]!="embedded":
                    for anchor in item["anchor_ids"]:
                        url=by_anchor[anchor]["url"]
                        direct,how=direct_destination(url)
                        access[url]=fetch.Reader._base(url,direct,how)
        # Redirect all generated artifacts into a temporary project-local area.
        with tempfile.TemporaryDirectory(dir=PRIVATE,prefix=".test-review-") as temporary,patch("briefing_access.review.PRIVATE",Path(temporary)):
            write_json(Path(temporary)/"phase2/inventory.json",read_json(inventory_path))
            target=Path(temporary)/"review-notes"/(manifest["fixtures"][0]["key"]+".md")
            target.parent.mkdir();target.write_text("My personal correction must survive.\n")
            render_review(manifest,normalized,access,{})
            self.assertEqual(target.read_text(),"My personal correction must survive.\n")
            self.assertEqual(len(list((Path(temporary)/"review").glob("*.md"))),17)


if __name__=="__main__":
    unittest.main()
