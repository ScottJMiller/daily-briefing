"""Source link accounting, including Medium's post-shaped Careers footer."""
import unittest
from briefing_eval.editorial import required_article_link, validate_inventory

class EditorialContractTests(unittest.TestCase):
    def test_medium_careers_footer_is_not_required_article(self):
        self.assertFalse(required_article_link({'label':'Careers','known_medium_article_url':True}))
        self.assertTrue(required_article_link({'label':'Actual article','known_medium_article_url':True}))

    def test_every_link_must_be_accounted_once(self):
        payload={'reading_policy':'selective','links':[{'anchor_id':'L1','label':'A'},{'anchor_id':'L2','label':'Forward'}]}
        result={'items':[],'ignored':[{'anchor_id':'L1','reason':'Navigation'}]}
        with self.assertRaisesRegex(ValueError,'Unaccounted'):validate_inventory(payload,result)
        result['ignored'].append({'anchor_id':'L2','reason':'Forward action'})
        validate_inventory(payload,result)
        result['ignored'].append({'anchor_id':'L1','reason':'Duplicate'})
        with self.assertRaisesRegex(ValueError,'duplicate'):validate_inventory(payload,result)
