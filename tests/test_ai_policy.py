from __future__ import annotations

import os
import unittest
from unittest.mock import patch

from ai_clients import ProviderConfig, ai_review_policy, run_ai_reviews


class AiPolicyTests(unittest.TestCase):
    def test_selective_policy_skips_high_confidence_low_risk(self) -> None:
        classification = {
            "category": "affordability",
            "confidence": 0.84,
            "safety_flags": [],
        }

        with patch.dict(os.environ, {"AI_REVIEW_MODE": "selective", "AI_REVIEW_CONFIDENCE_THRESHOLD": "0.72"}, clear=False):
            policy = ai_review_policy(classification, enabled=True)

        self.assertFalse(policy["eligible"])
        self.assertIn("high-confidence", policy["reason"])

    def test_selective_policy_reviews_safety_escalations(self) -> None:
        classification = {
            "category": "safety_escalation",
            "confidence": 0.96,
            "safety_flags": ["adverse_event"],
        }

        with patch.dict(os.environ, {"AI_REVIEW_MODE": "selective"}, clear=False):
            policy = ai_review_policy(classification, enabled=True)

        self.assertTrue(policy["eligible"])

    def test_same_provider_checker_is_not_duplicated(self) -> None:
        classification = {
            "category": "unknown",
            "confidence": 0.2,
            "safety_flags": [],
        }
        post = {"post_id": "p1", "platform": "X", "content": "unclear"}
        provider = ProviderConfig("groq", "fake", "https://example.test", "model-a")

        with patch("ai_clients.configured_providers", return_value=(provider, provider)):
            with patch("ai_clients.review_post", return_value={"ok": True, "role": "reasoner"}):
                reviews = run_ai_reviews(post, classification, enabled=True)

        self.assertEqual(len(reviews), 1)
        self.assertEqual(reviews[0]["role"], "reasoner")

    def test_tavily_context_is_passed_to_groq_review(self) -> None:
        classification = {
            "category": "safety_escalation",
            "confidence": 0.96,
            "safety_flags": ["adverse_event"],
        }
        post = {"post_id": "p2", "platform": "X", "content": "I had nausea after starting."}
        provider = ProviderConfig("groq", "fake", "https://example.test", "model-a")
        context = {
            "enabled": True,
            "source": "tavily",
            "query": "pharma social media adverse event reporting escalation pharmacovigilance best practices",
            "answer": "Escalate possible adverse events.",
            "guidance": ["Do not auto-publish adverse event content."],
            "results": [],
        }

        with patch("ai_clients.configured_providers", return_value=(provider, provider)):
            with patch("ai_clients._policy_context_for_review", return_value=context):
                with patch(
                    "ai_clients.review_post",
                    return_value={"ok": True, "role": "reasoner", "tavily_context": context},
                ) as review:
                    reviews = run_ai_reviews(post, classification, enabled=True)

        self.assertEqual(len(reviews), 1)
        self.assertEqual(reviews[0]["tavily_context"]["source"], "tavily")
        self.assertEqual(review.call_args.kwargs["policy_context"]["source"], "tavily")


if __name__ == "__main__":
    unittest.main()
