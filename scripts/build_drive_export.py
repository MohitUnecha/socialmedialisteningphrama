from __future__ import annotations

import argparse
import csv
import io
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app import summarize_output_files
from escalation_advisor import load_company_profile
from utils import ROOT, list_output_files


def clip(value: Any, limit: int) -> str:
    text = str(value or "").replace("\n", " ").strip()
    if limit <= 0:
        return text
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "..."


def csv_text(rows: list[list[Any]]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerows(rows)
    return buffer.getvalue()


def join_list(value: Any, limit: int) -> str:
    if not isinstance(value, list):
        return clip(value, limit)
    return clip("; ".join(str(item) for item in value), limit)


def output_payloads() -> list[dict[str, Any]]:
    outputs = list_output_files()
    payloads = [item.get("payload") or {} for item in outputs]
    return sorted(payloads, key=lambda item: str(item.get("post_id") or ""))


def triage_rows(payloads: list[dict[str, Any]], max_text: int) -> list[list[Any]]:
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
                join_list(payload.get("safety_flags"), 120),
                clip(policy.get("reason"), 120),
                len(reviews),
                clip(assurance.get("model_review"), 80),
                clip(tavily_context.get("source"), 80),
                clip(payload.get("original_post"), max_text),
                clip(payload.get("matched_response"), max_text),
                clip(payload.get("routing_reason"), 140),
            ]
        )
    return rows


def escalation_rows(payloads: list[dict[str, Any]], max_text: int) -> list[list[Any]]:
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
                join_list(advice.get("assigned_teams"), 140),
                join_list(payload.get("safety_flags"), 120),
                clip(advice.get("suggested_reviewer_response"), max_text),
                join_list(advice.get("suggested_actions"), max_text),
                intel.get("source"),
                clip(intel.get("answer"), max_text),
                resources.get("adverse_event_reporting"),
                resources.get("medical_information"),
            ]
        )
    return rows


def analytics_rows(payloads: list[dict[str, Any]]) -> list[list[Any]]:
    wrapped = [{"payload": payload, "folder": payload.get("destination")} for payload in payloads]
    summary = summarize_output_files(wrapped)
    rows: list[list[Any]] = [["Metric", "Value"]]
    for key in [
        "total",
        "routed_to_sprinklr",
        "escalated",
        "automation_rate",
        "escalation_rate",
        "average_confidence",
        "top_category",
    ]:
        rows.append([key, summary.get(key)])

    rows.append([])
    rows.append(["Category", "Count"])
    for label, count in Counter(summary.get("by_category") or {}).most_common():
        rows.append([label, count])

    rows.append([])
    rows.append(["Destination", "Count"])
    for label, count in Counter(summary.get("by_destination") or {}).most_common():
        rows.append([label, count])

    rows.append([])
    rows.append(["AI Review", "Count"])
    for label, count in (summary.get("ai_review") or {}).items():
        rows.append([label, count])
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


def build_export(max_text: int) -> dict[str, Any]:
    payloads = output_payloads()
    return {
        "triage_csv": csv_text(triage_rows(payloads, max_text)),
        "escalations_csv": csv_text(escalation_rows(payloads, max_text)),
        "analytics_csv": csv_text(analytics_rows(payloads)),
        "company_csv": csv_text(company_rows()),
        "counts": {
            "triage_rows": len(payloads) + 1,
            "escalation_rows": len([payload for payload in payloads if payload.get("escalation_advice")]) + 1,
        },
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build a compact Google Drive review queue export.")
    parser.add_argument("--max-text", type=int, default=0, help="Maximum text length per long spreadsheet cell. Use 0 for full text.")
    parser.add_argument("--output", type=Path, help="Optional JSON file path. Defaults to stdout.")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    max_text = 0 if args.max_text <= 0 else max(80, min(args.max_text, 600))
    payload = build_export(max_text)
    body = json.dumps(payload, indent=2, ensure_ascii=False)
    if args.output:
        target = args.output if args.output.is_absolute() else ROOT / args.output
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(body + "\n", encoding="utf-8")
    else:
        print(body)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
