from __future__ import annotations

from functools import lru_cache
from typing import Any

from intel import fetch_policy_intel
from utils import ROOT, read_json


COMPANY_PROFILE_PATH = ROOT / "data" / "fictional_company.json"


def load_company_profile() -> dict[str, Any]:
    return read_json(COMPANY_PROFILE_PATH)


_HIGH_PRIORITY_CATEGORIES = {
    "safety_escalation",
    "end_of_life",
    "media_press_inquiry",
    # Regulatory risk: comparative claims and unsupported medical claims both
    # carry High priority per MLR guidance.
    "competitor_mention",
    "misinformation",
}

_MEDIUM_HIGH_CATEGORIES = {
    "dark_humor",
    "unknown",
}


def _priority_for(flags: list[str], category: str) -> str:
    if "high_source_severity" in flags:
        return "High"
    if category in _HIGH_PRIORITY_CATEGORIES or "adverse_event" in flags:
        return "High"
    if "legal_threat" in flags or "drug_interaction_risk" in flags:
        return "High"
    if category in _MEDIUM_HIGH_CATEGORIES:
        return "Medium"
    return "Medium"


def _escalation_type(flags: list[str], category: str, text: str) -> str:
    lowered = text.lower()
    if "legal_threat" in flags or "lawsuit" in lowered or "attorney" in lowered:
        return "Legal or reputational risk"
    if "adverse_event" in flags or category == "safety_escalation":
        return "Potential adverse event"
    if "drug_interaction_risk" in flags:
        return "Drug interaction safety review"
    if category == "end_of_life":
        return "End-of-life compassionate review"
    if category == "competitor_mention":
        return "Competitor or comparative claim — regulatory review"
    if category == "media_press_inquiry":
        return "Media or press inquiry — corporate communications"
    if category == "dark_humor":
        return "Coping humour — tone and intent review"
    if category == "misinformation":
        return "Misinformation or unsupported medical claim — MLR review"
    if category == "unknown":
        return "Unknown or ambiguous issue"
    return "Human review required"


def _teams_for(escalation_type: str) -> list[str]:
    if escalation_type == "Potential adverse event":
        return ["Pharmacovigilance", "Medical Information", "MLR Review"]
    if escalation_type == "Legal or reputational risk":
        return ["Legal", "Corporate Communications", "MLR Review"]
    if escalation_type == "Drug interaction safety review":
        return ["Medical Information", "Pharmacovigilance", "MLR Review"]
    if escalation_type == "End-of-life compassionate review":
        return ["Patient Support", "Medical Information", "MLR Review"]
    if escalation_type == "Competitor or comparative claim — regulatory review":
        return ["Regulatory Affairs", "MLR Review", "Corporate Communications"]
    if escalation_type == "Media or press inquiry — corporate communications":
        return ["Corporate Communications", "Legal", "MLR Review"]
    if escalation_type == "Coping humour — tone and intent review":
        return ["Patient Support", "MLR Review"]
    if escalation_type == "Misinformation or unsupported medical claim — MLR review":
        return ["Regulatory Affairs", "MLR Review", "Medical Information", "Corporate Communications"]
    return ["Medical Information", "Patient Support", "MLR Review"]


def _draft_response(escalation_type: str, company: dict[str, Any]) -> str:
    resources = company["resources"]
    product = company["product"]["brand_name"]
    if escalation_type == "Potential adverse event":
        return (
            "Thank you for taking the time to share this. We cannot provide medical advice here. "
            "Please contact your healthcare professional for guidance. To report a side effect or product concern "
            f"about {product}, please use our reporting page: {resources['adverse_event_reporting']}."
        )
    if escalation_type == "Legal or reputational risk":
        return (
            "Thank you for taking the time to raise this concern. We are routing your message to the appropriate team for review. "
            f"For medical questions, please contact Medical Information: {resources['medical_information']}."
        )
    if escalation_type == "Drug interaction safety review":
        return (
            "Thank you for raising this question. Drug interaction queries require professional medical review. "
            f"Please speak with your pharmacist or healthcare professional directly. "
            f"For medical information about {product}, contact us here: {resources['medical_information']}."
        )
    if escalation_type == "End-of-life compassionate review":
        return (
            "Thank you for sharing something so personal with us. This message is being routed to our patient support team "
            "for a compassionate and individual response. We will not issue an automated reply to this post."
        )
    if escalation_type == "Competitor or comparative claim — regulatory review":
        return (
            "Thank you for sharing your experience. Questions that compare treatments require careful review by our team "
            "before we can respond. We will route this appropriately."
        )
    if escalation_type == "Media or press inquiry — corporate communications":
        return (
            "Thank you for reaching out. Media and press enquiries are handled exclusively by our corporate communications team. "
            "Please contact our press office for an official response."
        )
    if escalation_type == "Coping humour — tone and intent review":
        return (
            "Thank you for sharing your experience with such candour. We want to make sure our response is thoughtful "
            "and appropriate to your situation, so this is being reviewed before we reply."
        )
    if escalation_type == "Misinformation or unsupported medical claim — MLR review":
        return (
            "Thank you for sharing this. Because public posts about medical information need to be accurate and "
            "evidence-based, we're routing this to our medical and regulatory teams for review before replying. "
            f"For verified information about {product}, please contact Medical Information: {resources['medical_information']}."
        )
    return (
        "Thank you for taking the time to reach out. We are routing this to the right team for review. "
        f"General information about {product} is available here: {resources['clinical_results']}."
    )


@lru_cache(maxsize=16)
def _cached_intel(query: str) -> dict[str, Any]:
    return fetch_policy_intel(query=query, max_results=2)


def _query_for(escalation_type: str) -> str:
    if escalation_type == "Potential adverse event":
        return "pharma social media adverse event reporting escalation pharmacovigilance best practices"
    if escalation_type == "Legal or reputational risk":
        return "pharma social media legal threat escalation medical legal regulatory review best practices"
    if escalation_type == "Drug interaction safety review":
        return "pharma social media drug interaction safety review pharmacovigilance escalation best practices"
    if escalation_type == "End-of-life compassionate review":
        return "pharma social media end of life palliative patient response compassionate review best practices"
    if escalation_type == "Competitor or comparative claim — regulatory review":
        return "pharma social media competitor mention comparative claims regulatory MLR review best practices"
    if escalation_type == "Media or press inquiry — corporate communications":
        return "pharma social media press inquiry corporate communications response best practices"
    if escalation_type == "Coping humour — tone and intent review":
        return "pharma social media patient coping humour tone review MLR response best practices"
    if escalation_type == "Misinformation or unsupported medical claim — MLR review":
        return "pharma social media misinformation unsupported medical claim regulatory MLR review best practices"
    return "pharma social media unknown medical claim escalation MLR review best practices"


def build_escalation_advice(post: dict[str, Any], output: dict[str, Any]) -> dict[str, Any]:
    company = load_company_profile()
    flags = [str(flag) for flag in output.get("safety_flags") or []]
    category = str(output.get("category") or "unknown")
    text = str(output.get("original_post") or post.get("content") or "")
    escalation_type = _escalation_type(flags, category, text)
    intel = _cached_intel(_query_for(escalation_type))

    product = company["product"]
    resources = company["resources"]
    suggested_actions = [
        "Do not auto-publish a response.",
        "Preserve the original post, timestamp, platform, and routing rationale in the case record.",
        "Have the assigned reviewer confirm whether this is an adverse event, product quality complaint, legal issue, or general support issue.",
        "Use only MLR-approved copy before responding publicly.",
    ]
    if escalation_type == "Potential adverse event":
        suggested_actions.extend(
            [
                "Create a pharmacovigilance intake case for possible adverse event review.",
                "If a public response is approved, prioritize healthcare professional contact and adverse event reporting.",
                "Reference safety information or reporting resources instead of clinical benefit claims.",
            ]
        )
    else:
        suggested_actions.append("If appropriate, direct the user to the fictional clinical results or patient support resource after MLR approval.")

    return {
        "priority": _priority_for(flags, category),
        "escalation_type": escalation_type,
        "assigned_teams": _teams_for(escalation_type),
        "suggested_actions": suggested_actions,
        "suggested_reviewer_response": _draft_response(escalation_type, company),
        "company_context": {
            "company_name": company["company"]["name"],
            "product": product["brand_name"],
            "generic_name": product["generic_name"],
            "disease_area": product["disease_area"],
            "clinical_results_summary": company["clinical_results"]["fictional_results"],
            "clinical_results_note": company["clinical_results"]["limitations"],
            "resources": {
                "clinical_results": resources["clinical_results"],
                "safety_information": resources["safety_information"],
                "adverse_event_reporting": resources["adverse_event_reporting"],
                "patient_support": resources["patient_support"],
                "financial_assistance": resources["financial_assistance"],
                "medical_information": resources["medical_information"],
            },
        },
        "background_intel": {
            "source": intel.get("source"),
            "query": intel.get("query"),
            "answer": intel.get("answer"),
            "results": intel.get("results", []),
        },
        "disclaimer": company["company"]["compliance_note"],
    }
