"""Regression checks for the reader's concrete source-review corrections."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from briefing_access.content import extract_content
from briefing_access.formats import event_metadata
from briefing_access.amendments import apply_access_review
from briefing_access.fetch import Reader
from briefing_access.storage import sha256
from bs4 import BeautifulSoup


class CorrectedExtractionTests(unittest.TestCase):
    def test_short_post_is_complete_without_a_word_count_threshold(self):
        data=extract_content('<title>Short post</title><article><div class="post-body">All of the post.</div></article>','https://archive.example.org/123')
        self.assertEqual(data['status'],'full_text')
        self.assertEqual(data['content_scope'],'post')
        self.assertLess(data['word_count'],200)

    def test_paper_abstract_keeps_the_pdf_and_excludes_navigation(self):
        html='<meta name="citation_title" content="Paper title"><blockquote class="abstract">Abstract: Actual research abstract.</blockquote><a href="/pdf/2610.12345">View PDF</a><nav>Not the abstract</nav>'
        data=extract_content(html,'https://arxiv.org/abs/2610.12345')
        self.assertEqual(data['content_kind'],'paper')
        self.assertEqual(data['content_scope'],'abstract')
        self.assertNotIn('navigation',data['text'])
        self.assertEqual(data['related_links'][0]['url'],'https://arxiv.org/pdf/2610.12345')

    def test_youtube_structured_description_is_not_video_playback(self):
        html='<meta name="title" content="Actual tutorial"><script>const config=["videoSummaryParagraphViewModel"]; const data={"videoSummaryParagraphViewModel":{"text":{"content":"A useful tutorial description."}}}; neverExecuteThis()</script>'
        data=extract_content(html,'https://www.youtube.com/watch?v=example')
        self.assertEqual(data['title'],'Actual tutorial')
        self.assertEqual(data['text'],'A useful tutorial description.')
        self.assertEqual(data['status'],'excerpt_only')
        self.assertEqual(data['content_kind'],'video')

    def test_video_with_no_description_returns_only_its_title(self):
        data=extract_content('<meta name="title" content="A video">','https://www.youtube.com/watch?v=example')
        self.assertEqual(data['status'],'title_only')
        self.assertEqual(data['content_scope'],'video_description')

    def test_model_card_and_release_notes_can_be_short_complete_pages(self):
        for url,selector,scope in [('https://huggingface.co/owner/model','model-card-content','model_card'),('https://github.com/owner/repo/releases/tag/v1','markdown-body','release_notes')]:
            data=extract_content('<title>Release</title><nav>Exclude</nav><div class="'+selector+'">Complete supplied text.</div>',url)
            self.assertEqual(data['status'],'full_text')
            self.assertEqual(data['content_scope'],scope)
            self.assertNotIn('Exclude',data['text'])

    def test_blog_main_body_wins_over_acknowledgements_only_extraction(self):
        body='Main research findings and practical limitations. '*60
        html='<title>Research</title><main><h1>Research</h1><section>'+body+'</section><section>Acknowledgements</section></main>'
        with patch('briefing_access.content.trafilatura.extract',return_value='Acknowledgements only'):
            data=extract_content(html,'https://example.org/blog/research')
        self.assertIn('Main research findings',data['text'])
        self.assertGreater(data['word_count'],200)

    def test_event_dates_respect_daylight_saving_transition(self):
        soup=BeautifulSoup('<div id="tns-webinar-heading"><h1>Testing agents</h1><h2>November 4, 2026, 9:00 am PT | 12:00 pm ET</h2></div>','html.parser')
        event=event_metadata(soup,'https://example.org/event')
        self.assertEqual(event['starts_local'],'2026-11-04T12:00:00-05:00')
        self.assertNotIn('ends_at',event)

    def test_on_demand_event_does_not_invent_a_future_start_time(self):
        soup=BeautifulSoup('<div id="tns-webinar-heading"><h1>Postgres</h1><h2>October 21, 2026, NOW ON DEMAND</h2></div>','html.parser')
        event=event_metadata(soup,'https://example.org/event')
        self.assertEqual(event['availability'],'on_demand')
        self.assertNotIn('starts_at',event)

    def test_human_review_trims_footer_and_keeps_a_new_hashed_snapshot(self):
        with tempfile.TemporaryDirectory() as temp,patch('briefing_access.fetch.relative',side_effect=lambda p:str(p)):
            reader=Reader(Path(temp)/'access')
            result=reader._base('https://example.org/post','https://example.org/post','original')
            result.update(status='excerpt_only',word_count=9)
            before=reader._save(reader.cache_path(result['original_url']),result,text="Primary body. Gotta Cure 'Em All\nUnrelated recommendations.")
            prior_path=before['text_path']
            notes='evaluation/private/review-notes/example.md'
            config={'notes':{notes:'a'*64},'access':{result['original_url']:{'notes_path':notes,'locator':'item 14','reason':'Reviewed complete thread.','trim_end':"Gotta Cure 'Em All"}}}
            revised=apply_access_review(before,config,reader)
            self.assertTrue(Path(revised['text_path']).read_text().endswith("Gotta Cure 'Em All"))
            self.assertNotEqual(prior_path,revised['text_path'])
            self.assertIn('Unrelated recommendations',Path(prior_path).read_text())
            self.assertEqual(revised['text_sha256'],sha256(Path(revised['text_path']).read_bytes()))


if __name__=='__main__':unittest.main()
