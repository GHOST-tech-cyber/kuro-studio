import unittest
from datetime import datetime, timezone
from datetime import datetime, timezone

from kuro_learning import (
    ContentDiscovery, ContentListing, DiscoveryStatus, ExerciseCoach,
)


class FakeContentProvider:
    def __init__(self, rows):
        self.rows = rows
        self.calls = []

    def search(self, title, region):
        self.calls.append((title, region))
        return self.rows


class ContentDiscoveryTests(unittest.TestCase):
    def test_no_provider_does_not_invent_availability(self):
        result = ContentDiscovery().find("Example Movie", "IN")
        self.assertEqual(result.status, DiscoveryStatus.PROVIDER_UNAVAILABLE)
        self.assertEqual(result.listings, ())
        self.assertIn("will not guess", result.message)

    def test_verified_provider_results_are_returned(self):
        row = ContentListing(
            "Example Movie", "Example Stream", "IN", "Included with subscription",
            "https://stream.example.com/title/123", datetime.now(timezone.utc).isoformat(),
        )
        provider = FakeContentProvider([row])
        result = ContentDiscovery(provider).find("Example Movie", "IN")
        self.assertEqual(result.status, DiscoveryStatus.RESULTS)
        self.assertEqual(result.listings, (row,))
        self.assertEqual(provider.calls, [("Example Movie", "IN")])

    def test_wrong_region_and_insecure_urls_are_filtered(self):
        rows = [
            ContentListing("A", "Service", "US", "Available", "https://service.example/a", datetime.now(timezone.utc).isoformat()),
            ContentListing("B", "Service", "IN", "Available", "http://service.example/b", datetime.now(timezone.utc).isoformat()),
            ContentListing("C", "Service", "IN", "Available", "https://service.example/c", datetime.now(timezone.utc).isoformat()),
        ]
        result = ContentDiscovery(FakeContentProvider(rows)).find("Movie", "IN")
        self.assertEqual(result.status, DiscoveryStatus.RESULTS)
        self.assertEqual([item.title for item in result.listings], ["C"])

    def test_stale_availability_record_is_filtered(self):
        row = ContentListing("Old", "Service", "IN", "Available", "https://service.example/old", "2020-01-01T00:00:00Z")
        result = ContentDiscovery(FakeContentProvider([row])).find("Movie", "IN")
        self.assertEqual(result.status, DiscoveryStatus.NO_VERIFIED_RESULTS)

    def test_no_usable_result_has_clear_status(self):
        result = ContentDiscovery(FakeContentProvider([])).find("Movie", "IN")
        self.assertEqual(result.status, DiscoveryStatus.NO_VERIFIED_RESULTS)

    def test_provider_exception_is_reported_without_leaking_exception(self):
        class BrokenProvider:
            def search(self, title, region):
                raise RuntimeError("private API credential detail")
        result = ContentDiscovery(BrokenProvider()).find("Movie", "IN")
        self.assertEqual(result.status, DiscoveryStatus.PROVIDER_UNAVAILABLE)
        self.assertNotIn("credential", result.message)

    def test_invalid_query_and_region_are_rejected(self):
        discovery = ContentDiscovery()
        with self.assertRaises(ValueError):
            discovery.find("", "IN")
        with self.assertRaises(ValueError):
            discovery.find("Movie", "India")


class ExerciseCoachTests(unittest.TestCase):
    def setUp(self):
        self.coach = ExerciseCoach()

    def test_squat_guide_uses_simple_steps_and_cues(self):
        guide = self.coach.explain("squats")
        self.assertIsNotNone(guide)
        self.assertEqual(guide.name, "Bodyweight squat")
        self.assertGreaterEqual(len(guide.steps), 3)
        self.assertTrue(guide.safety_note)

    def test_plank_alias_resolves(self):
        self.assertEqual(self.coach.explain("front plank").exercise_id, "plank")

    def test_glute_bridge_alias_resolves(self):
        self.assertEqual(self.coach.explain("hip bridge").exercise_id, "glute_bridge")

    def test_wall_glute_bridge_has_its_own_correct_instructions(self):
        guide = self.coach.explain("wall glute bridge")
        self.assertEqual(guide.exercise_id, "wall_glute_bridge")
        self.assertTrue(any("wall" in step.lower() for step in guide.steps))

    def test_pushup_alias_resolves(self):
        self.assertEqual(self.coach.explain("push-ups").exercise_id, "pushup")

    def test_unknown_exercise_is_not_guessed(self):
        self.assertIsNone(self.coach.explain("dangerous advanced lift"))

    def test_video_link_is_a_search_not_an_assumed_video(self):
        url = self.coach.video_search_url("squat")
        self.assertTrue(url.startswith("https://www.youtube.com/results?"))
        self.assertIn("search_query=", url)

    def test_unknown_exercise_has_no_video_link(self):
        with self.assertRaises(ValueError):
            self.coach.video_search_url("unknown exercise")


if __name__ == "__main__":
    unittest.main(verbosity=2)
