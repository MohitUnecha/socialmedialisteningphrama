from __future__ import annotations

import csv
import io
import zipfile
from collections import Counter
from typing import Any

from escalation_advisor import load_company_profile
from utils import RESPONSE_BANK_PATH, list_output_files, load_response_bank


def _payloads() -> list[dict[str, Any]]:
    outputs = list_output_files()
    payloads = [item.get("payload") or {} for item in outputs]
    return sorted(payloads, key=lambda item: (str(item.get("destination") != "Escalations"), str(item.get("post_id") or "")))


def _csv(rows: list[list[Any]], delimiter: str = ",") -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=delimiter, lineterminator="\n")
    writer.writerows(rows)
    return buffer.getvalue()


def _join(value: Any) -> str:
    if isinstance(value, list):
        return "; ".join(str(item) for item in value)
    return str(value or "")


def reviewer_view_rows(payloads: list[dict[str, Any]]) -> list[list[Any]]:
    rows: list[list[Any]] = [
        [
            "Decision",
            "Post ID",
            "Platform",
            "Category",
            "Priority",
            "Original Post",
            "Approved or Suggested Response",
            "Next Action",
            "Why It Routed",
        ]
    ]
    for payload in payloads:
        advice = payload.get("escalation_advice") or {}
        response = payload.get("matched_response") or advice.get("suggested_reviewer_response") or ""
        priority = advice.get("priority") or ("Low" if payload.get("status") == "Routed to Sprinklr" else "Medium")
        rows.append(
            [
                payload.get("status"),
                payload.get("post_id"),
                payload.get("platform"),
                payload.get("category"),
                priority,
                payload.get("original_post"),
                response,
                payload.get("reviewer_next_action"),
                payload.get("routing_reason"),
            ]
        )
    return rows


def triage_rows(payloads: list[dict[str, Any]]) -> list[list[Any]]:
    rows: list[list[Any]] = [
        [
            "Post ID",
            "Platform",
            "Category",
            "Status",
            "Confidence",
            "Destination",
            "Safety Flags",
            "AI Policy",
            "AI Attempted",
            "Agent Assurance",
            "Tavily Context",
            "Original Post",
            "Matched Response",
            "Routing Reason",
        ]
    ]
    for payload in payloads:
        policy = payload.get("ai_review_policy") or {}
        assurance = payload.get("agent_assurance") or {}
        reviews = payload.get("ai_reviews") or []
        tavily_context = next((review.get("tavily_context") for review in reviews if review.get("tavily_context")), {})
        confidence = payload.get("confidence")
        rows.append(
            [
                payload.get("post_id"),
                payload.get("platform"),
                payload.get("category"),
                payload.get("status"),
                round(float(confidence), 2) if isinstance(confidence, (int, float)) else "",
                payload.get("destination"),
                _join(payload.get("safety_flags")),
                policy.get("reason"),
                len(reviews),
                assurance.get("model_review"),
                tavily_context.get("source"),
                payload.get("original_post"),
                payload.get("matched_response"),
                payload.get("routing_reason"),
            ]
        )
    return rows


def escalation_rows(payloads: list[dict[str, Any]]) -> list[list[Any]]:
    rows: list[list[Any]] = [
        [
            "Post ID",
            "Platform",
            "Priority",
            "Escalation Type",
            "Assigned Teams",
            "Safety Flags",
            "Suggested Reviewer Response",
            "Suggested Actions",
            "Tavily Source",
            "Tavily Context",
            "AE Reporting",
            "Medical Information",
        ]
    ]
    for payload in payloads:
        advice = payload.get("escalation_advice") or {}
        if not advice:
            continue
        company = advice.get("company_context") or {}
        resources = company.get("resources") or {}
        intel = advice.get("background_intel") or {}
        rows.append(
            [
                payload.get("post_id"),
                payload.get("platform"),
                advice.get("priority"),
                advice.get("escalation_type"),
                _join(advice.get("assigned_teams")),
                _join(payload.get("safety_flags")),
                advice.get("suggested_reviewer_response"),
                _join(advice.get("suggested_actions")),
                intel.get("source"),
                intel.get("answer"),
                resources.get("adverse_event_reporting"),
                resources.get("medical_information"),
            ]
        )
    return rows


def analytics_rows(payloads: list[dict[str, Any]]) -> list[list[Any]]:
    by_status = Counter(str(payload.get("status") or "Unknown") for payload in payloads)
    by_category = Counter(str(payload.get("category") or "unknown") for payload in payloads)
    by_destination = Counter(str(payload.get("destination") or "Unknown") for payload in payloads)
    by_platform = Counter(str(payload.get("platform") or "Unknown") for payload in payloads)
    ai_attempted = sum(len(payload.get("ai_reviews") or []) for payload in payloads)
    ai_successful = sum(len([review for review in payload.get("ai_reviews") or [] if review.get("ok")]) for payload in payloads)
    total = len(payloads)
    escalated = by_destination.get("Escalations", 0)
    routed = total - escalated
    confidence_values = [float(payload["confidence"]) for payload in payloads if isinstance(payload.get("confidence"), (int, float))]
    rows: list[list[Any]] = [
        ["Metric", "Value"],
        ["total", total],
        ["routed_to_sprinklr", routed],
        ["escalated", escalated],
        ["automation_rate", round((routed / total) * 100, 1) if total else 0],
        ["escalation_rate", round((escalated / total) * 100, 1) if total else 0],
        ["average_confidence", round((sum(confidence_values) / len(confidence_values)) * 100, 1) if confidence_values else 0],
        ["groq_attempted", ai_attempted],
        ["groq_successful", ai_successful],
        [],
        ["Status", "Count"],
    ]
    rows.extend(by_status.most_common())
    rows.append([])
    rows.append(["Category", "Count"])
    rows.extend(by_category.most_common())
    rows.append([])
    rows.append(["Destination", "Count"])
    rows.extend(by_destination.most_common())
    rows.append([])
    rows.append(["Platform", "Count"])
    rows.extend(by_platform.most_common())
    return rows


def approved_answer_rows() -> list[list[Any]]:
    bank = load_response_bank(RESPONSE_BANK_PATH)
    rows = [["Category", "Pre-approved", "Owner", "Version", "Response"]]
    for category, template in sorted(bank.items()):
        rows.append(
            [
                category,
                "Yes" if template.get("pre_approved") else "No",
                template.get("owner"),
                template.get("version"),
                template.get("response"),
            ]
        )
    return rows


def company_rows() -> list[list[Any]]:
    company = load_company_profile()
    product = company["product"]
    resources = company["resources"]
    rows = [
        ["Field", "Value"],
        ["Company", company["company"]["name"]],
        ["Compliance note", company["company"]["compliance_note"]],
        ["Product", product["brand_name"]],
        ["Generic name", product["generic_name"]],
        ["Disease area", product["disease_area"]],
        ["Fictional study", company["clinical_results"]["study_name"]],
        ["Clinical note", company["clinical_results"]["limitations"]],
    ]
    for item in company["clinical_results"]["fictional_results"]:
        rows.append(["Fictional clinical result", item])
    for name, url in resources.items():
        rows.append([name.replace("_", " "), url])
    return rows


def sheet_tabs() -> list[dict[str, Any]]:
    payloads = _payloads()
    return [
        {"name": "Reviewer View", "rows": reviewer_view_rows(payloads)},
        {"name": "Triage Queue", "rows": triage_rows(payloads)},
        {"name": "Escalation Advice", "rows": escalation_rows(payloads)},
        {"name": "Analytics", "rows": analytics_rows(payloads)},
        {"name": "Approved Answers", "rows": approved_answer_rows()},
        {"name": "Company Context", "rows": company_rows()},
    ]


def sheet_export_payload() -> dict[str, Any]:
    tabs = sheet_tabs()
    return {
        "sheets_new_url": "https://sheets.new",
        "primary_tab": "Reviewer View",
        "tabs": tabs,
        "instructions": [
            "Use the in-app Google Sheets wizard once.",
            "Copy the bundled Apps Script into script.google.com and deploy it as a Web App.",
            "Paste the Web App URL into this app.",
            "After that, every triage run automatically creates or updates the reviewer Sheet in that Google account.",
        ],
    }


def reviewer_tsv() -> str:
    payloads = _payloads()
    return _csv(reviewer_view_rows(payloads), delimiter="\t")


def csv_pack_bytes() -> bytes:
    memory = io.BytesIO()
    with zipfile.ZipFile(memory, mode="w", compression=zipfile.ZIP_DEFLATED) as archive:
        for tab in sheet_tabs():
            name = tab["name"].lower().replace(" ", "_")
            archive.writestr(f"{name}.csv", _csv(tab["rows"]))
        archive.writestr(
            "README.txt",
            "\n".join(
                [
                    "Asteron Social Media Triage Google Sheets Export",
                    "",
                    "This pack is designed for any Google account.",
                    "The browser UI can auto-sync by using the bundled Google Apps Script Web App.",
                    "No Google Cloud project, OAuth client ID, or service account is required.",
                    "If you do not want live sync, import these CSV files into your own Google Sheet.",
                    "",
                ]
            ),
        )
    return memory.getvalue()
