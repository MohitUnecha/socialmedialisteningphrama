from __future__ import annotations

import unittest

from router import process_post
from utils import load_response_bank, normalize_post, reset_outputs


class RouterTests(unittest.TestCase):
    def setUp(self) -> None:
        reset_outputs()
        self.response_bank = load_response_bank()

    def test_approved_affordability_post_routes_to_platform_folder(self) -> None:
        post = normalize_post(
            {
                "post_id": "route_1",
                "platform": "X",
                "content": "My copay is too expensive. Are support options available?",
            }
        )

        result = process_post(post, self.response_bank, use_ai=False)

        self.assertEqual(result["status"], "Routed to Sprinklr")
        self.assertEqual(result["destination"], "X")
        self.assertTrue(result["matched_response"])

    def test_safety_post_routes_to_escalation_without_response(self) -> None:
        post = normalize_post(
            {
                "post_id": "route_2",
                "platform": "instagram",
                "content": "I stopped the medication after severe headaches.",
            }
        )

        result = process_post(post, self.response_bank, use_ai=False)

        self.assertEqual(result["status"], "Escalated for human review")
        self.assertEqual(result["destination"], "Escalations")
        self.assertIsNone(result["matched_response"])
        self.assertIn("escalation_advice", result)
        self.assertEqual(result["escalation_advice"]["escalation_type"], "Potential adverse event")
        self.assertTrue(result["escalation_advice"]["suggested_actions"])

    def test_composed_response_mentions_handle(self) -> None:
        post = normalize_post(
            {
                "post_id": "route_3",
                "platform": "reddit",
                "author": "u/costawarepatient",
                "content": "My copay is too expensive. Are support options available?",
            }
        )

        result = process_post(post, self.response_bank, use_ai=False)

        self.assertEqual(result["destination"], "Reddit")
        self.assertIn("@costawarepatient", result["matched_response"])

    def test_degenerate_handle_does_not_produce_empty_mention(self) -> None:
        for handle in ["@", "  @  ", ""]:
            post = normalize_post(
                {
                    "post_id": f"deg_{handle!r}",
                    "platform": "x",
                    "handle": handle,
                    "content": "My copay is too expensive.",
                }
            )
            result = process_post(post, self.response_bank, use_ai=False)
            self.assertNotIn("Hi @ ", result["matched_response"] or "")
            self.assertNotIn("Hi @ —", result["matched_response"] or "")

    def test_non_dict_and_missing_fields_survive_normalization(self) -> None:
        from utils import normalize_post as norm
        # normalize_post must tolerate non-dict and empty inputs
        for raw in [None, [], "string", {}, {"content": None, "platform": None}]:
            post = norm(raw if isinstance(raw, dict) else {}, index=0)
            result = process_post(post, self.response_bank, use_ai=False)
            self.assertEqual(result["destination"], "Escalations")

    def test_expanded_adverse_event_catches_severe_nausea(self) -> None:
        post = normalize_post(
            {
                "post_id": "route_4",
                "platform": "facebook",
                "content": "I had severe nausea and blood clot after my second dose.",
            }
        )

        result = process_post(post, self.response_bank, use_ai=False)

        self.assertEqual(result["destination"], "Escalations")
        self.assertIn("adverse_event", result["safety_flags"])


if __name__ == "__main__":
    unittest.main()
