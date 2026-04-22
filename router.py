from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from ai_clients import ai_review_policy, reconcile_classification, run_ai_reviews
from classifier import classify_post
from escalation_advisor import build_escalation_advice
from response_composer import compose_matched_response
from utils import OUTPUT_ROOT, ROOT, ensure_output_dirs, safe_filename, utc_now_iso, write_json


ESCALATION_CATEGORIES = {
    "unknown",
    "safety_escalation",
    # New escalation categories — require human review before any public response
    "end_of_life",          # Compassionate review required — no automated response
    "competitor_mention",   # Regulatory risk — comparative claims must be MLR-reviewed
    "media_press_inquiry",  # Must go to corporate comms before any response
    "dark_humor",           # Tone and intent review — ambiguous context
}

# Any routed post must clear this confidence bar; below it we escalate to review
# even if a pre-approved response exists. Keeps weak rule matches out of production.
LOW_CONFIDENCE_FLOOR = 0.55


def _response_for_category(category: str, response_bank: dict[str, dict[str, Any]]) -> dict[str, Any] | None:
    response = response_bank.get(category)
    if not response or not response.get("pre_approved"):
        return None
    return response


def _destination_for(post: dict[str, Any], category: str, matched_response: dict[str, Any] | None) -> tuple[str, str]:
    if category in ESCALATION_CATEGORIES:
        return "Escalations", f"category is {category}"
    if not matched_response:
        return "Escalations", "no pre-approved response in response bank"
    return str(post.get("platform") or "Unknown"), "recognized category with pre-approved response and no safety trigger"


def _agent_assurance(output: dict[str, Any]) -> dict[str, Any]:
    reviews = output.get("ai_reviews") or []
    successful_reviews = [review for review in reviews if review.get("ok")]
    failed_reviews = [review for review in reviews if review and not review.get("ok")]
    escalated = output.get("destination") == "Escalations"
    safety_flags = output.get("safety_flags") or []

    if successful_reviews:
        model_review = "passed"
    elif failed_reviews:
        model_review = "failed_with_rules_fallback"
    elif (output.get("ai_review_policy") or {}).get("eligible"):
        model_review = "eligible_not_run"
    else:
        model_review = "not_required"

    safeguards = ["pre-approved response required", "deterministic rules always run first"]
    if safety_flags:
        safeguards.append("safety flag escalation")
    if escalated:
        safeguards.append("human review required before response")
    else:
        safeguards.append("auto-route only after approved response match")
    if successful_reviews:
        safeguards.append("Groq review recorded")
        if any((review.get("tavily_context") or {}).get("enabled") for review in successful_reviews):
            safeguards.append("Tavily context included in Groq reasoning")

    return {
        "risk_level": "High" if escalated else "Low",
        "automation_allowed": not escalated,
        "human_review_required": escalated,
        "model_review": model_review,
        "tavily_context_used": any((review.get("tavily_context") or {}).get("enabled") for review in reviews),
        "safeguards": safeguards,
    }


def _reviewer_next_action(output: dict[str, Any]) -> str:
    if output.get("destination") == "Escalations":
        advice = output.get("escalation_advice") or {}
        escalation_type = advice.get("escalation_type") or "human review"
        return f"Send to {escalation_type} workflow before any public response."
    return "Queue the pre-approved response for publishing review."


def _agent_tool_audit(output: dict[str, Any], matched_response: dict[str, Any] | None) -> dict[str, Any]:
    reviews = output.get("ai_reviews") or []
    groq_review = next((review for review in reviews if review.get("provider") == "groq"), None)
    tavily_context = next((review.get("tavily_context") for review in reviews if review.get("tavily_context")), None)

    return {
        "rules_engine": {
            "used": True,
            "category": output.get("category"),
            "confidence": output.get("confidence"),
            "signals": output.get("classification_rationale") or [],
            "safety_flags": output.get("safety_flags") or [],
        },
        "response_bank": {
            "used": bool(matched_response),
            "pre_approved": bool(matched_response and matched_response.get("pre_approved")),
            "owner": matched_response.get("owner") if matched_response else None,
            "version": matched_response.get("version") if matched_response else None,
        },
        "tavily_context": {
            "used": bool(tavily_context and tavily_context.get("enabled")),
            "source": tavily_context.get("source") if tavily_context else None,
            "query": tavily_context.get("query") if tavily_context else None,
        },
        "groq_review": {
            "used": bool(groq_review),
            "ok": bool(groq_review and groq_review.get("ok")),
            "model": groq_review.get("model") if groq_review else None,
            "verdict": groq_review.get("category") if groq_review else None,
            "confidence": groq_review.get("confidence") if groq_review else None,
        },
        "final_gate": {
            "status": output.get("status"),
            "destination": output.get("destination"),
            "reason": output.get("routing_reason"),
            "next_action": _reviewer_next_action(output),
        },
    }


def process_post(
    post: dict[str, Any],
    response_bank: dict[str, dict[str, Any]],
    use_ai: bool = False,
    logger: logging.Logger | None = None,
) -> dict[str, Any]:
    trace: list[dict[str, Any]] = []

    classification = classify_post(post)
    trace.append({
        "step": "classifier",
        "category": classification["category"],
        "confidence": round(float(classification.get("confidence") or 0), 3),
        "source": classification.get("source"),
        "safety_flags": classification.get("safety_flags") or [],
        "alternatives": [
            {"category": a["category"], "score": a["score"]}
            for a in (classification.get("alternatives") or [])
        ],
        "note": (classification.get("rationale") or [""])[-1],
    })

    ai_policy = ai_review_policy(classification, enabled=use_ai)
    trace.append({
        "step": "ai_policy",
        "eligible": bool(ai_policy.get("eligible")),
        "reason": ai_policy.get("reason"),
    })

    ai_reviews = run_ai_reviews(post, classification, enabled=use_ai)
    if ai_reviews:
        trace.append({
            "step": "ai_reviews",
            "count": len(ai_reviews),
            "successful": sum(1 for r in ai_reviews if r.get("ok")),
            "verdicts": [
                {"role": r.get("role"), "category": r.get("category"),
                 "confidence": r.get("confidence"), "should_override": r.get("should_override"), "ok": r.get("ok")}
                for r in ai_reviews
            ],
        })

    final_classification = reconcile_classification(classification, ai_reviews)
    if final_classification.get("ai_reconciled"):
        trace.append({
            "step": "ai_reconcile",
            "final_category": final_classification["category"],
            "final_confidence": round(float(final_classification.get("confidence") or 0), 3),
            "note": (final_classification.get("rationale") or [""])[-1],
        })

    category = str(final_classification["category"])
    matched_response = _response_for_category(category, response_bank)
    composed_response = compose_matched_response(post, category, matched_response)
    trace.append({
        "step": "response_match",
        "pre_approved": bool(matched_response),
        "mention": composed_response.get("mention") if composed_response else None,
    })

    destination, routing_reason = _destination_for(post, category, matched_response)
    trace.append({"step": "destination_initial", "destination": destination, "reason": routing_reason})

    if destination != "Escalations" and final_classification.get("safety_flags"):
        destination = "Escalations"
        routing_reason = "safety flags present after classification"
        trace.append({"step": "safety_gate", "destination": destination, "reason": routing_reason})

    # Low-confidence floor: even a pre-approved match shouldn't auto-publish
    # if the classifier (or AI reconciler) isn't sure what this post is.
    if destination != "Escalations":
        conf = float(final_classification.get("confidence") or 0)
        if conf < LOW_CONFIDENCE_FLOOR:
            destination = "Escalations"
            routing_reason = f"confidence {conf:.2f} below floor {LOW_CONFIDENCE_FLOOR:.2f}"
            trace.append({"step": "confidence_gate", "destination": destination, "reason": routing_reason})

    status = "Escalated for human review" if destination == "Escalations" else "Routed to Sprinklr"
    trace.append({"step": "final", "status": status, "destination": destination, "reason": routing_reason})
    output = {
        "post_id": post["post_id"],
        "original_post": post["content"],
        "platform": post["platform"],
        "timestamp": post.get("timestamp"),
        "drug": post.get("drug"),
        "disease": post.get("disease"),
        "category": category,
        "sentiment": final_classification.get("sentiment"),
        "confidence": final_classification.get("confidence"),
        "matched_response": composed_response["response"] if composed_response else None,
        "approved_response_template": composed_response["base_template"] if composed_response else None,
        "response_personalization": {
            "used": bool(composed_response),
            "note": composed_response["personalization_note"] if composed_response else None,
        },
        "status": status,
        "routing_reason": routing_reason,
        "destination": destination,
        "safety_flags": final_classification.get("safety_flags", []),
        "classification_rationale": final_classification.get("rationale", []),
        "ai_review_policy": ai_policy,
        "ai_reviews": ai_reviews,
        "decision_trace": trace,
        "processed_at": utc_now_iso(),
    }

    if destination == "Escalations":
        output["escalation_advice"] = build_escalation_advice(post, output)
    output["agent_assurance"] = _agent_assurance(output)
    output["agent_tool_audit"] = _agent_tool_audit(output, matched_response)
    output["reviewer_next_action"] = _reviewer_next_action(output)

    folder = OUTPUT_ROOT / destination
    folder.mkdir(parents=True, exist_ok=True)
    filename = f"{safe_filename(post['post_id'])}_{safe_filename(category)}.json"
    output_path = folder / filename
    try:
        output["output_path"] = str(output_path.relative_to(ROOT))
    except ValueError:
        output["output_path"] = output_path.name
    write_json(output_path, output)

    if logger:
        logger.info(
            "%s | %s | %s | %s | %s",
            post["post_id"],
            post["platform"],
            category,
            status,
            routing_reason,
        )

    return output


def process_posts(
    posts: list[dict[str, Any]],
    response_bank: dict[str, dict[str, Any]],
    use_ai: bool = False,
    logger: logging.Logger | None = None,
) -> dict[str, Any]:
    ensure_output_dirs()
    results: list[dict[str, Any]] = []
    failures: list[dict[str, Any]] = []
    for post in posts:
        try:
            results.append(process_post(post, response_bank, use_ai=use_ai, logger=logger))
        except Exception as exc:
            # Isolate: a single bad post must not sink the whole batch. Record
            # the failure and surface it as an escalation-style result so the
            # reviewer sees it in the queue. We defensively extract fields —
            # the post object itself may be what broke.
            def _safe(key: str) -> str:
                try:
                    return str(post.get(key)) if isinstance(post, dict) else ""
                except Exception:
                    return ""
            pid = _safe("post_id") or "unknown"
            if logger:
                logger.error("process_post failed | %s | %s: %s", pid, type(exc).__name__, exc)
            failures.append({"post_id": pid, "error": f"{type(exc).__name__}: {exc}"})
            results.append({
                "post_id": pid,
                "original_post": _safe("content"),
                "platform": _safe("platform") or "Unknown",
                "category": "unknown",
                "confidence": 0,
                "status": "Escalated for human review",
                "routing_reason": f"processing error: {type(exc).__name__}",
                "destination": "Escalations",
                "safety_flags": [],
                "matched_response": None,
                "processing_error": str(exc)[:400],
                "processed_at": utc_now_iso(),
            })
    summary = summarize_results(results)
    if failures:
        summary["processing_failures"] = failures
    return {"summary": summary, "results": results}


def summarize_results(results: list[dict[str, Any]]) -> dict[str, Any]:
    by_status: dict[str, int] = {}
    by_category: dict[str, int] = {}
    by_destination: dict[str, int] = {}
    by_platform: dict[str, int] = {}
    safety_flags: dict[str, int] = {}
    escalation_types: dict[str, int] = {}
    escalation_priorities: dict[str, int] = {}
    ai_review: dict[str, int] = {"eligible": 0, "skipped": 0, "attempted": 0, "successful": 0, "failed": 0}
    confidence_total = 0.0
    confidence_count = 0
    for result in results:
        by_status[result["status"]] = by_status.get(result["status"], 0) + 1
        by_category[result["category"]] = by_category.get(result["category"], 0) + 1
        by_destination[result["destination"]] = by_destination.get(result["destination"], 0) + 1
        by_platform[result["platform"]] = by_platform.get(result["platform"], 0) + 1
        confidence = result.get("confidence")
        if isinstance(confidence, (int, float)):
            confidence_total += float(confidence)
            confidence_count += 1
        for flag in result.get("safety_flags") or []:
            safety_flags[str(flag)] = safety_flags.get(str(flag), 0) + 1
        policy = result.get("ai_review_policy") or {}
        if policy.get("eligible"):
            ai_review["eligible"] += 1
        else:
            ai_review["skipped"] += 1
        reviews = result.get("ai_reviews") or []
        ai_review["attempted"] += len(reviews)
        ai_review["successful"] += len([review for review in reviews if review.get("ok")])
        ai_review["failed"] += len([review for review in reviews if review and not review.get("ok")])
        advice = result.get("escalation_advice") or {}
        if advice:
            escalation_type = str(advice.get("escalation_type") or "Human review required")
            priority = str(advice.get("priority") or "Medium")
            escalation_types[escalation_type] = escalation_types.get(escalation_type, 0) + 1
            escalation_priorities[priority] = escalation_priorities.get(priority, 0) + 1
    total = len(results)
    escalated = by_destination.get("Escalations", 0)
    top_category = max(by_category.items(), key=lambda item: item[1])[0] if by_category else "n/a"
    return {
        "total": total,
        "routed_to_sprinklr": total - escalated,
        "escalated": escalated,
        "automation_rate": round(((total - escalated) / total) * 100, 1) if total else 0,
        "escalation_rate": round((escalated / total) * 100, 1) if total else 0,
        "average_confidence": round((confidence_total / confidence_count) * 100, 1) if confidence_count else 0,
        "top_category": top_category,
        "by_status": by_status,
        "by_category": by_category,
        "by_destination": by_destination,
        "by_platform": by_platform,
        "safety_flags": safety_flags,
        "escalation_types": escalation_types,
        "escalation_priorities": escalation_priorities,
        "ai_review": ai_review,
    }


def output_file_count(root: Path = OUTPUT_ROOT) -> int:
    if not root.exists():
        return 0
    return len(list(root.glob("*/*.json")))
