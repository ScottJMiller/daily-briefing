"""Regression checks for provenance, access honesty, identity, and event timing."""

import copy
import importlib.util
from pathlib import Path
import tempfile
import unittest
import uuid

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("phase1", ROOT / "scripts/validate_phase1.py")
phase1 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(phase1)


class ContractRegressionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.schema = phase1.load_json(ROOT / "schemas/library.schema.json")
        cls.example = phase1.load_json(ROOT / "examples/library.json")

    def validate(self, bundle):
        phase1.validate_bundle(bundle, self.schema)

    def test_newsletter_summary_is_valid_without_claiming_full_article_access(self):
        self.validate(self.example)

    def test_unretrieved_full_text_claim_is_rejected(self):
        changed = copy.deepcopy(self.example)
        changed["articles"][0]["summary"]["scope"] = "full_text"
        with self.assertRaises(phase1.ContractError):
            self.validate(changed)

    def test_blocked_article_cannot_be_completed_with_a_newsletter_summary(self):
        changed = copy.deepcopy(self.example)
        article = changed["articles"][0]
        article["retrieval"].update(status="login_required", method="authenticated_browser", attempted_at="2026-10-29T00:07:00Z", reason="Test: logged-out reading session.")
        article["reading_state"] = "completed"
        with self.assertRaises(phase1.ContractError):
            self.validate(changed)

    def test_complete_embedded_technique_retains_newsletter_scope(self):
        changed = copy.deepcopy(self.example)
        article = changed["articles"][0]
        article["retrieval"].update(status="embedded_text", method="newsletter", attempted_at="2026-10-29T00:07:00Z", retrieved_at="2026-10-29T00:07:00Z", snapshot_path="evaluation/private/embedded.txt", snapshot_sha256="a" * 64, reason=None)
        article["reading_state"] = "completed"
        article["content_kind"] = "prompt"
        self.validate(changed)

    def test_full_text_access_requires_a_content_snapshot(self):
        changed = copy.deepcopy(self.example)
        changed["articles"][0]["retrieval"].update(status="full_text", method="http", attempted_at="2026-10-29T00:07:00Z", retrieved_at="2026-10-29T00:07:00Z")
        with self.assertRaises(phase1.ContractError):
            self.validate(changed)

    def test_user_note_cannot_point_to_a_missing_record(self):
        changed = copy.deepcopy(self.example)
        changed["notes"][0]["target_ids"] = [str(uuid.uuid4())]
        with self.assertRaises(phase1.ContractError):
            self.validate(changed)

    def test_record_ids_are_unique_across_entity_types(self):
        changed = copy.deepcopy(self.example)
        changed["topics"][0]["id"] = changed["articles"][0]["id"]
        with self.assertRaises(phase1.ContractError):
            self.validate(changed)

    def test_ical_export_does_not_imply_registration(self):
        changed = copy.deepcopy(self.example)
        event = changed["events"][0]
        event["calendar_export_path"] = "exports/event.ics"
        self.validate(changed)
        self.assertEqual(event["registration_status"], "unknown")

    def test_event_end_must_follow_start(self):
        changed = copy.deepcopy(self.example)
        changed["events"][0]["ends_at"] = "2026-10-29T10:00:00+01:00"
        with self.assertRaises(phase1.ContractError):
            self.validate(changed)

    def test_inferred_relationship_requires_generation_provenance(self):
        changed = copy.deepcopy(self.example)
        changed["relationships"][0]["origin"] = "inferred"
        with self.assertRaises(phase1.ContractError):
            self.validate(changed)

    def test_source_paths_are_portable_and_cannot_traverse_directories(self):
        for bad_path in ("/tmp/mail.eml", "../mail.eml", "data/../../mail.eml", "C:/mail.eml", "data\\mail.eml"):
            with self.subTest(path=bad_path):
                changed = copy.deepcopy(self.example)
                changed["messages"][0]["raw_path"] = bad_path
                with self.assertRaises(phase1.ContractError):
                    self.validate(changed)

    def test_tampered_private_snapshot_is_rejected(self):
        manifest = phase1.load_json(ROOT / "evaluation/manifest.json")
        if not (ROOT / manifest["fixtures"][0]["raw_path"]).exists():
            self.skipTest("Private snapshots are not present in this checkout.")
        registry = phase1.load_json(ROOT / "config/sources.json")
        manifest["fixtures"][0]["raw_sha256"] = "0" * 64
        with self.assertRaises(phase1.ContractError):
            phase1.validate_evaluation(ROOT, manifest, registry, require_private=False)

    def test_wrong_local_event_clock_is_rejected_even_if_instant_matches(self):
        manifest = phase1.load_json(ROOT / "evaluation/manifest.json")
        registry = phase1.load_json(ROOT / "config/sources.json")
        webinar = next(f for f in manifest["fixtures"] if f["key"] == "kdnuggets-webinar-2026-10-28")
        webinar["event_groups"][0]["expected_local_start"] = "2026-10-29T10:00:00+00:00"
        with tempfile.TemporaryDirectory() as empty_checkout:
            with self.assertRaises(phase1.ContractError):
                phase1.validate_evaluation(Path(empty_checkout), manifest, registry, require_private=False)

    def test_portable_checkout_is_distinct_from_complete_private_evaluation_set(self):
        manifest = phase1.load_json(ROOT / "evaluation/manifest.json")
        registry = phase1.load_json(ROOT / "config/sources.json")
        with tempfile.TemporaryDirectory() as empty_checkout:
            path = Path(empty_checkout)
            missing, groups = phase1.validate_evaluation(path, manifest, registry, require_private=False)
            self.assertEqual((missing, groups), (32, 59))
            with self.assertRaises(phase1.ContractError):
                phase1.validate_evaluation(path, manifest, registry, require_private=True)


if __name__ == "__main__":
    unittest.main()
