from __future__ import annotations

import unittest

from classifier import classify_post
from utils import normalize_post


class ClassifierTests(unittest.TestCase):
    def test_affordability_matches_cost_language(self) -> None:
        post = normalize_post(
            {
                "post_id": "t1",
                "platform": "X",
                "content": "I cannot afford this medication even with insurance.",
            }
        )

        result = classify_post(post)

        self.assertEqual(result["category"], "affordability")
        self.assertEqual(result["safety_flags"], [])

    def test_adverse_event_escalates_before_response_matching(self) -> None:
        post = normalize_post(
            {
                "post_id": "t2",
                "platform": "reddit",
                "content": "I had severe nausea and dizziness after starting treatment.",
            }
        )

        result = classify_post(post)

        self.assertEqual(result["category"], "safety_escalation")
        self.assertIn("adverse_event", result["safety_flags"])

    def test_unknown_when_no_topic_or_sentiment_signal(self) -> None:
        post = normalize_post(
            {
                "post_id": "t3",
                "platform": "facebook",
                "content": "Can someone explain what happened yesterday?",
            }
        )

        result = classify_post(post)

        self.assertEqual(result["category"], "unknown")


if __name__ == "__main__":
    unittest.main()

