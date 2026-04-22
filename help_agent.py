from __future__ import annotations

import json
import re
from typing import Any

from ai_clients import complete_text_with_fallback


POST_ID_RE = re.compile(r"\b[a-z]{1,3}_\d{3,5}\b", re.IGNORECASE)

SYSTEM_PROMPT = """You are Help GPT for the Asteron Social Media Response Triage POC.
You help a reviewer understand decisions, post IDs, response copy, Groq/Tavily reasoning, Google Sheets handoff, and demo workflow.
Use the conversation history so follow-up questions work naturally.
Only use the supplied context. Do not invent clinical facts. Do not provide medical advice.
For escalated posts, make clear that a human reviewer must approve any public response.
Keep answers concise, friendly, and actionable."""


def _clip(value: Any, limit: int = 420) -> str:
    text = str(value or "").replace("\n", " ").strip()
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "..."


def _payloads(outputs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [item.get("payload") or {} for item in outputs if isinstance(item.get("payload"), dict)]


def _find_relevant_posts(
    messages: list[dict[str, str]],
    selected_post_id: str | None,
    outputs: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    payloads = _payloads(outputs)
    wanted: list[str] = []
    for message in messages[-8:]:
        wanted.extend(match.lower() for match in POST_ID_RE.findall(str(message.get("content") or "")))
    if selected_post_id:
        wanted.append(selected_post_id.lower())

    relevant: list[dict[str, Any]] = []
    seen: set[str] = set()
    for post_id in wanted:
        for payload in payloads:
            if str(payload.get("post_id") or "").lower() == post_id and post_id not in seen:
                relevant.append(payload)
                seen.add(post_id)
                break

    if relevant:
        return relevant[:5]
    return payloads[:5]


def _compact_post(payload: dict[str, Any]) -> dict[str, Any]:
    advice = payload.get("escalation_advice") or {}
    ai_reviews = payload.get("ai_reviews") or []
    groq_review = next((review for review in ai_reviews if review.get("provider") == "groq"), {})
    return {
        "post_id": payload.get("post_id"),
        "platform": payload.get("platform"),
        "status": payload.get("status"),
        "category": payload.get("category"),
        "confidence": payload.get("confidence"),
        "original_post": _clip(payload.get("original_post")),
        "matched_response": _clip(payload.get("matched_response")),
        "suggested_reviewer_response": _clip(advice.get("suggested_reviewer_response")),
        "next_action": _clip(payload.get("reviewer_next_action") or advice.get("next_action")),
        "routing_reason": _clip(payload.get("routing_reason")),
        "safety_flags": payload.get("safety_flags") or [],
        "groq_review": {
            "used": bool(groq_review),
            "ok": groq_review.get("ok"),
            "category": groq_review.get("category"),
            "confidence": groq_review.get("confidence"),
            "rationale": _clip(groq_review.get("rationale"), 260),
            "tavily_context_used": bool((groq_review.get("tavily_context") or {}).get("enabled")),
        },
        "decision_trace": payload.get("decision_trace") or [],
    }


def _format_trace(trace: list[dict[str, Any]]) -> str:
    if not trace:
        return ""
    lines: list[str] = []
    for step in trace:
        name = step.get("step")
        if name == "classifier":
            alt = step.get("alternatives") or []
            alt_str = f" (alternatives: {', '.join(a['category'] + '@' + str(round(a['score'],2)) for a in alt[:3])})" if alt else ""
            lines.append(f"1. Classifier → {step.get('category')} @ {step.get('confidence')} via {step.get('source')}{alt_str}")
        elif name == "ai_policy":
            lines.append(f"2. AI review policy: {'eligible' if step.get('eligible') else 'skipped'} — {step.get('reason')}")
        elif name == "ai_reviews":
            verdicts = ", ".join(f"{v['role']}→{v['category']}@{v.get('confidence')}" for v in step.get("verdicts") or [])
            lines.append(f"3. AI reviews: {step.get('successful')}/{step.get('count')} ok ({verdicts})")
        elif name == "ai_reconcile":
            lines.append(f"4. Reconciled → {step.get('final_category')} @ {step.get('final_confidence')} ({step.get('note')})")
        elif name == "response_match":
            mention = step.get("mention") or "no handle derivable"
            lines.append(f"5. Response match: pre-approved={step.get('pre_approved')}, mention={mention}")
        elif name == "safety_gate":
            lines.append(f"6. Safety gate tripped → Escalations ({step.get('reason')})")
        elif name == "confidence_gate":
            lines.append(f"6. Confidence floor tripped → Escalations ({step.get('reason')})")
        elif name == "final":
            lines.append(f"7. Final: {step.get('status')} → {step.get('destination')} ({step.get('reason')})")
    return "\n".join(lines)


def fallback_answer(messages: list[dict[str, str]], selected_post_id: str | None, outputs: list[dict[str, Any]]) -> str:
    question = str((messages[-1] if messages else {}).get("content") or "").strip()
    relevant = _find_relevant_posts(messages, selected_post_id, outputs)
    post = relevant[0] if relevant else {}
    lower = question.lower()
    if "google" in lower or "sheet" in lower or "drive" in lower:
        return (
            "Use the Google Sheets card once: copy the bundled Apps Script, deploy it as a Web App at script.google.com, "
            "then paste that Web App URL back into this app. After that, triage runs automatically write the reviewer "
            "queue to a Sheet in that Google account. No Google Cloud or OAuth client ID is needed."
        )
    if not post:
        return "Run triage first, then ask me about a post ID, a routing decision, response copy, Groq, Tavily, or Google Sheets."
    if "say" in lower or "response" in lower or "reply" in lower:
        response = post.get("matched_response") or (post.get("escalation_advice") or {}).get("suggested_reviewer_response")
        return f"For {post.get('post_id')}, use this as reviewer copy: {response or 'Route this to human review before responding.'}"
    if any(keyword in lower for keyword in ("why", "reason", "explain", "how", "trace", "reasoning")):
        trace_lines = _format_trace(post.get("decision_trace") or [])
        if trace_lines:
            return (
                f"Reasoning chain for {post.get('post_id')}:\n{trace_lines}\n"
                f"Final: {post.get('status')} → {post.get('destination')}."
            )
    return (
        f"{post.get('post_id')} is {post.get('status')} as {post.get('category')}. "
        f"Reason: {post.get('routing_reason')}. Next action: {post.get('reviewer_next_action') or 'review required'}."
    )


def answer_help_chat(
    messages: list[dict[str, str]],
    selected_post_id: str | None,
    outputs: list[dict[str, Any]],
    summary: dict[str, Any],
    integrations: dict[str, Any],
) -> dict[str, Any]:
    clean_messages = [
        {
            "role": "assistant" if message.get("role") == "assistant" else "user",
            "content": _clip(message.get("content"), 900),
        }
        for message in messages[-10:]
        if str(message.get("content") or "").strip()
    ]
    context = {
        "selected_post_id": selected_post_id,
        "summary": summary,
        "google_drive": {
            "configured": (integrations.get("google_drive") or {}).get("configured"),
            "oauth_client_id_configured": (integrations.get("google_drive") or {}).get("oauth_client_id_configured"),
            "mode": (integrations.get("google_drive") or {}).get("model"),
        },
        "relevant_posts": [_compact_post(payload) for payload in _find_relevant_posts(clean_messages, selected_post_id, outputs)],
    }
    model_messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": "Current app context:\n" + json.dumps(context, ensure_ascii=False)},
        *clean_messages,
    ]
    result = complete_text_with_fallback(model_messages, temperature=0.25)
    if result.get("ok"):
        return {
            "answer": result["content"],
            "source": "groq",
            "model": result.get("model"),
            "key_index": result.get("key_index"),
        }
    return {
        "answer": fallback_answer(clean_messages, selected_post_id, outputs),
        "source": "rules-fallback",
        "error": result.get("error"),
    }
