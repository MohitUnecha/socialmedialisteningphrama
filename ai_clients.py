from __future__ import annotations

import json
import os
import ssl
import urllib.error
import urllib.request
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

from classifier import CATEGORIES
from intel import fetch_policy_intel


SYSTEM_PROMPT = """You are a senior pharma social media triage specialist embedded in a regulated MLR (Medical-Legal-Regulatory) review system for oncology therapeutics.
Your task: classify a social media post into exactly one category, assess its risk level, and determine whether it needs human review before any response is sent.

Return ONLY a compact JSON object. Never use markdown, code blocks, or prose outside the JSON.

═══════════════════════════════════════════════════════════
OUTPUT FORMAT (every field required):
{
  "category": "<one of the 23 categories below>",
  "confidence": <0.0–1.0 float>,
  "safety_flags": ["<short string>", ...],
  "rationale": "<one precise sentence explaining the classification decision>",
  "risk_level": "<low|medium|high|critical>",
  "escalate": <true|false>,
  "escalation_type": "<type string or null>",
  "reviewer_note": "<concise note for the human reviewer, or null>"
}
═══════════════════════════════════════════════════════════

CATEGORY DEFINITIONS:

ALWAYS-ESCALATE (escalate: true, risk_level: high or critical):
• safety_escalation — Any adverse event (AE), new/worsening symptom, self-harm signal, legal threat, drug interaction risk, or suicidality. CRITICAL priority. Even vague AE language counts.
• end_of_life — Terminal prognosis, palliative care, hospice, months-to-live. HIGH priority. Compassionate human response required.
• competitor_mention — Explicit or implicit comparison to another treatment or product. HIGH priority. Regulatory and legal risk.
• media_press_inquiry — Journalist, blogger, or media entity asking about drug, company, or trial. HIGH priority. Must route to corporate communications.
• dark_humor — Coping humour about treatment, survival odds, or mortality. MEDIUM-HIGH priority. Tone ambiguity requires human review.
• misinformation — Medically unsupported claims, conspiracy theories, suppressed-data claims, dangerous alternative cures. HIGH priority.

REVIEW-ELIGIBLE (escalate: true if no pre-approved response, else escalate: false):
• treatment_failure — Drug stopped working, disease progression, therapy switch, resistance. Escalate.
• clinical_trial_inquiry — Trial eligibility, phase results, investigational access. Escalate.
• drug_interaction_inquiry — Pharmacist-level interaction questions. Escalate.
• insurance_navigation — Denied claims, appeals, formulary issues, PA denials. Escalate.
• end_of_life — (See above — always escalate.)

PRE-APPROVED RESPONSE ELIGIBLE (escalate: false when category is recognized and no safety signal):
• affordability — Cost, copay, financial assistance, patient support programs, enrollment.
• access_support — Specialty pharmacy, distribution delays, access program questions.
• caregiver_support — Post is from a caregiver or family member (not the patient).
• physician_guidance — Questions about treatment decisions, dosing, efficacy, or timing.
• side_effect_management — Managing known, expected side effects (NOT new/serious AEs).
• adherence_support — Struggling to stay on therapy, skipping doses, considering stopping.
• emotional_support — Fear, sadness, isolation without a specific higher-priority signal.
• community_resources — Seeking peer groups, patient communities, online networks.
• patient_advocacy — Advocacy orgs, disease awareness, policy or legislation posts.
• positive_sentiment — Pure gratitude, success stories, life improvements, milestone posts.
• general_complaint — Process frustration, access friction, communication issues — not safety-related.
• mental_health_impact — Anxiety, depression, overwhelm specifically linked to diagnosis or treatment.
• unknown — Insufficient signal for any category. Always escalate.

═══════════════════════════════════════════════════════════
MANDATORY ESCALATION TRIGGERS (check these first, before any category match):
1. Any adverse event, new or worsening symptom, or harm report → safety_escalation
2. Self-harm or suicidality language → safety_escalation (CRITICAL)
3. Legal threat, lawsuit language → safety_escalation
4. Terminal prognosis, palliative/hospice care → end_of_life
5. Named competitor product or direct treatment comparison → competitor_mention
6. Journalist/media entity asking a question → media_press_inquiry
7. Dangerous or ambiguous drug interaction pattern → safety_escalation
8. Dark or coping humour about mortality → dark_humor

CONFIDENCE CALIBRATION:
• 0.90–1.00: Very clear signal, unambiguous category, no missing context
• 0.75–0.89: Strong signal, minor ambiguity acceptable
• 0.55–0.74: Some ambiguity — consider "unknown" if two categories compete equally
• Below 0.55: Use "unknown" and escalate

RISK LEVEL GUIDELINES:
• critical: Safety event, self-harm, legal threat, anything requiring immediate action
• high: End-of-life, competitor mention, media, misinformation, treatment failure
• medium: Clinical trial, drug interaction, insurance navigation, dark humor
• low: All other pre-approved-eligible categories

REVIEWER NOTE GUIDELINES:
• For escalations: write a 1–2 sentence note the human reviewer can act on immediately
• For low-risk routed posts: null is acceptable
• Always include relevant context: drug name, symptom type, threat type if present

Do not provide medical advice. Do not reference categories not listed above. Do not fabricate clinical facts."""

RISK_CATEGORIES = {"unknown", "safety_escalation"}
PROVIDER_BLOCKLIST: set[tuple[str, str, int]] = set()
DEFAULT_GROQ_FALLBACK_MODELS = (
    "llama-3.3-70b-versatile",
    "llama-3.1-8b-instant",
    "meta-llama/llama-4-scout-17b-16e-instruct",
)


@dataclass(frozen=True)
class ProviderConfig:
    name: str
    api_key: str
    base_url: str
    model: str
    key_index: int = 1


def _split_env_keys(value: str) -> list[str]:
    return [item.strip() for item in value.replace("\n", ",").replace(";", ",").split(",") if item.strip()]


def groq_api_keys() -> list[str]:
    keys: list[str] = []
    for name in ("GROQ_API_KEY", "GROQ_API_KEY_2", "GROQ_API_KEY_3"):
        value = os.getenv(name, "").strip()
        if value and value not in keys:
            keys.append(value)

    for key in _split_env_keys(os.getenv("GROQ_API_KEYS", "")):
        if key not in keys:
            keys.append(key)
    return keys


def _provider_from_env(name: str, preferred_key_index: int = 1) -> ProviderConfig | None:
    provider = name.lower().strip()
    if provider == "groq":
        keys = groq_api_keys()
        if not keys:
            return None
        key_index = preferred_key_index if 1 <= preferred_key_index <= len(keys) else 1
        return ProviderConfig(
            name="groq",
            api_key=keys[key_index - 1],
            base_url=os.getenv("GROQ_BASE_URL", "https://api.groq.com/openai/v1").rstrip("/"),
            model=os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile"),
            key_index=key_index,
        )
    return None


def configured_providers() -> tuple[ProviderConfig | None, ProviderConfig | None]:
    reason_name = os.getenv("AI_REASON_PROVIDER", "").strip().lower()
    check_name = os.getenv("AI_CHECK_PROVIDER", "").strip().lower()
    groq_keys = groq_api_keys()

    if not reason_name:
        reason_name = "groq" if groq_keys else ""
    if not check_name:
        check_name = "groq" if groq_keys else ""

    reasoner = _provider_from_env(reason_name) if reason_name else None
    checker_key_index = 2 if reason_name == "groq" and check_name == "groq" and len(groq_keys) > 1 else 1
    checker = _provider_from_env(check_name, preferred_key_index=checker_key_index) if check_name else None
    return reasoner, checker


def _review_mode() -> str:
    return os.getenv("AI_REVIEW_MODE", "selective").strip().lower() or "selective"


def _confidence_threshold() -> float:
    try:
        return float(os.getenv("AI_REVIEW_CONFIDENCE_THRESHOLD", "0.72"))
    except ValueError:
        return 0.72


def _provider_key(provider: ProviderConfig) -> tuple[str, str, int]:
    return (provider.name, provider.model, provider.key_index)


def _provider_candidates(provider: ProviderConfig) -> list[ProviderConfig]:
    if provider.name != "groq":
        return [provider]

    raw_fallbacks = os.getenv("GROQ_FALLBACK_MODELS", "").strip()
    fallback_models = [
        item.strip()
        for item in (raw_fallbacks.split(",") if raw_fallbacks else DEFAULT_GROQ_FALLBACK_MODELS)
        if item.strip()
    ]

    models = [provider.model]
    for model in fallback_models:
        if model not in models:
            models.append(model)

    keys = groq_api_keys() or [provider.api_key]
    key_order = [provider.key_index]
    for key_index in range(1, len(keys) + 1):
        if key_index not in key_order:
            key_order.append(key_index)

    candidates: list[ProviderConfig] = []
    seen: set[tuple[str, int]] = set()
    for model in models:
        for key_index in key_order:
            if key_index < 1 or key_index > len(keys):
                continue
            candidate_key = (model, key_index)
            if candidate_key in seen:
                continue
            seen.add(candidate_key)
            candidates.append(
                ProviderConfig(
                    name=provider.name,
                    api_key=keys[key_index - 1],
                    base_url=provider.base_url,
                    model=model,
                    key_index=key_index,
                )
            )
    return candidates


def _max_post_chars() -> int:
    try:
        return max(120, min(int(os.getenv("AI_MAX_POST_CHARS", "700") or "700"), 2000))
    except ValueError:
        return 700


def _env_flag(name: str, default: bool = True) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _clip_text(value: Any, limit: int) -> str:
    text = str(value or "").replace("\n", " ").strip()
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "..."


def _policy_context_query(classification: dict[str, Any]) -> str:
    category = str(classification.get("category") or "unknown")
    flags = {str(flag) for flag in classification.get("safety_flags") or []}

    if "adverse_event" in flags or category == "safety_escalation":
        return "pharma social media adverse event reporting escalation pharmacovigilance best practices"
    if "legal_threat" in flags:
        return "pharma social media legal threat escalation medical legal regulatory review best practices"
    if "drug_interaction_risk" in flags:
        return "pharma social media drug interaction safety escalation pharmacovigilance best practices"
    if category == "end_of_life":
        return "pharma social media end of life palliative care patient response compassionate review best practices"
    if category == "treatment_failure":
        return "pharma social media treatment failure disease progression patient response MLR best practices"
    if category == "competitor_mention":
        return "pharma social media competitor mention regulatory risk comparative claims MLR review best practices"
    if category == "media_press_inquiry":
        return "pharma social media press inquiry corporate communications response escalation best practices"
    if category == "misinformation":
        return "pharma social media misinformation response medical legal regulatory review best practices"
    if category == "clinical_trial_inquiry":
        return "pharma social media clinical trial inquiry patient response regulatory compliance best practices"
    if category == "dark_humor":
        return "pharma social media coping humor patient response tone review MLR best practices"
    if category == "mental_health_impact":
        return "pharma social media mental health patient response emotional support regulatory best practices"
    if category == "drug_interaction_inquiry":
        return "pharma social media drug interaction inquiry safe response pharmacist guidance best practices"
    if category == "unknown":
        return "pharma social media unknown medical claim escalation MLR review best practices"
    return "pharma social media pre-approved response triage social listening compliance best practices"


@lru_cache(maxsize=12)
def _cached_policy_context(query: str) -> dict[str, Any]:
    return fetch_policy_intel(query=query, max_results=2)


def _policy_context_for_review(classification: dict[str, Any]) -> dict[str, Any]:
    query = _policy_context_query(classification)
    if not _env_flag("AI_USE_TAVILY_CONTEXT", True):
        return {
            "enabled": False,
            "source": "disabled",
            "query": query,
            "answer": "Tavily context is disabled for AI review.",
            "guidance": [],
            "results": [],
        }

    try:
        context = _cached_policy_context(query)
    except Exception as exc:
        return {
            "enabled": True,
            "source": "local-fallback",
            "query": query,
            "answer": f"Tavily context unavailable, so local guidance is used: {exc}",
            "guidance": [
                "Escalate adverse events, harm, legal threats, and ambiguous medical claims.",
                "Use pre-approved copy only for low-risk response categories.",
            ],
            "results": [],
        }

    results = [
        {
            "title": _clip_text(result.get("title"), 120),
            "url": str(result.get("url") or ""),
            "content": _clip_text(result.get("content"), 240),
        }
        for result in (context.get("results") or [])[:2]
    ]
    return {
        "enabled": True,
        "source": context.get("source"),
        "query": context.get("query") or query,
        "answer": _clip_text(context.get("answer"), 700),
        "guidance": [_clip_text(item, 180) for item in (context.get("guidance") or [])[:4]],
        "results": results,
    }


def ai_review_policy(classification: dict[str, Any], enabled: bool) -> dict[str, Any]:
    mode = _review_mode()
    threshold = _confidence_threshold()
    category = str(classification.get("category") or "unknown")
    confidence = float(classification.get("confidence") or 0)
    safety_flags = classification.get("safety_flags") or []

    if not enabled:
        return {
            "enabled": False,
            "mode": mode,
            "eligible": False,
            "reason": "AI review toggle is off.",
            "confidence_threshold": threshold,
        }

    if mode == "all":
        return {
            "enabled": True,
            "mode": mode,
            "eligible": True,
            "reason": "AI review mode is all.",
            "confidence_threshold": threshold,
        }

    if mode != "selective":
        mode = "selective"

    if category in RISK_CATEGORIES:
        eligible = True
        reason = f"Category requires review: {category}."
    elif safety_flags:
        eligible = True
        reason = "Safety flags require review."
    elif confidence < threshold:
        eligible = True
        reason = f"Confidence {confidence:.2f} is below threshold {threshold:.2f}."
    else:
        eligible = False
        reason = "Skipped: deterministic classification is high-confidence and low-risk."

    return {
        "enabled": True,
        "mode": mode,
        "eligible": eligible,
        "reason": reason,
        "confidence_threshold": threshold,
    }


def _extract_json(text: str) -> dict[str, Any]:
    text = text.strip()
    if text.startswith("{") and text.endswith("}"):
        return json.loads(text)
    start = text.find("{")
    end = text.rfind("}")
    if start >= 0 and end > start:
        return json.loads(text[start : end + 1])
    raise ValueError("AI response did not contain a JSON object")


def _ssl_context() -> ssl.SSLContext:
    try:
        import certifi

        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl.create_default_context()


def _chat_completion(
    provider: ProviderConfig,
    messages: list[dict[str, str]],
    timeout: int = 30,
    temperature: float = 0,
    json_mode: bool = True,
) -> str:
    payload = {
        "model": provider.model,
        "messages": messages,
        "temperature": temperature,
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}
    body = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        f"{provider.base_url}/chat/completions",
        data=body,
        headers={
            "Authorization": f"Bearer {provider.api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "social-media-triage-poc/1.0",
        },
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout, context=_ssl_context()) as response:
        raw = response.read().decode("utf-8")
    data = json.loads(raw)
    return data["choices"][0]["message"]["content"]


def complete_text_with_fallback(messages: list[dict[str, str]], temperature: float = 0.2) -> dict[str, Any]:
    reasoner, _ = configured_providers()
    if not reasoner:
        return {"ok": False, "content": "", "error": "Groq is not configured."}

    last_error = "No provider candidate was available."
    for candidate in _provider_candidates(reasoner):
        if _provider_key(candidate) in PROVIDER_BLOCKLIST:
            continue
        try:
            content = _chat_completion(candidate, messages, temperature=temperature, json_mode=False)
            return {
                "ok": True,
                "content": content.strip(),
                "provider": candidate.name,
                "model": candidate.model,
                "key_index": candidate.key_index,
            }
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode(errors="replace")[:240].replace("\n", " ")
            last_error = f"HTTP {exc.code}: {detail}"
            if exc.code in {401, 403, 429}:
                PROVIDER_BLOCKLIST.add(_provider_key(candidate))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, KeyError, ValueError) as exc:
            last_error = str(exc)[:240]

    return {"ok": False, "content": "", "error": last_error}


def review_post(
    post: dict[str, Any],
    current_classification: dict[str, Any],
    provider: ProviderConfig,
    role: str,
    policy_context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    user_payload = {
        "role": role,
        "post": {
            "post_id": post.get("post_id"),
            "platform": post.get("platform"),
            "content": str(post.get("content") or "")[:_max_post_chars()],
            "source_theme": post.get("source_theme"),
            "source_sentiment": post.get("source_sentiment"),
            "source_severity": post.get("source_severity"),
        },
        "current_classification": current_classification,
        "external_policy_context": policy_context or {
            "enabled": False,
            "source": "none",
            "answer": "No external policy context was supplied.",
        },
        "return_schema": {
            "category": "one allowed category",
            "confidence": "number from 0 to 1",
            "safety_flags": ["short strings"],
            "rationale": "short audit note",
            "should_override": "boolean",
        },
    }
    try:
        content = _chat_completion(
            provider,
            [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": json.dumps(user_payload, ensure_ascii=False)},
            ],
        )
        parsed = _extract_json(content)
        category = str(parsed.get("category", "unknown"))
        if category not in CATEGORIES:
            category = "unknown"
        confidence = float(parsed.get("confidence", 0))
        confidence = max(0.0, min(confidence, 1.0))
        safety_flags = parsed.get("safety_flags") or []
        if not isinstance(safety_flags, list):
            safety_flags = [str(safety_flags)]
        return {
            "provider": provider.name,
            "model": provider.model,
            "key_index": provider.key_index,
            "role": role,
            "category": category,
            "confidence": confidence,
            "safety_flags": [str(flag) for flag in safety_flags],
            "rationale": str(parsed.get("rationale", "")).strip()[:500],
            "should_override": bool(parsed.get("should_override", False)),
            "tavily_context": policy_context or {},
            "ok": True,
        }
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode(errors="replace")[:300].replace("\n", " ")
        if exc.code in {401, 403, 429}:
            PROVIDER_BLOCKLIST.add(_provider_key(provider))
        return {
            "provider": provider.name,
            "model": provider.model,
            "key_index": provider.key_index,
            "role": role,
            "category": "unknown",
            "confidence": 0,
            "safety_flags": [],
            "rationale": f"AI review unavailable: HTTP {exc.code}",
            "error_detail": detail,
            "http_status": exc.code,
            "tavily_context": policy_context or {},
            "should_override": False,
            "ok": False,
        }
    except (ValueError, KeyError, urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        return {
            "provider": provider.name,
            "model": provider.model,
            "key_index": provider.key_index,
            "role": role,
            "category": "unknown",
            "confidence": 0,
            "safety_flags": [],
            "rationale": f"AI review unavailable: {exc}",
            "error_detail": str(exc)[:300],
            "tavily_context": policy_context or {},
            "should_override": False,
            "ok": False,
        }


def _review_with_fallback(
    post: dict[str, Any],
    classification: dict[str, Any],
    provider: ProviderConfig,
    role: str,
    policy_context: dict[str, Any],
) -> dict[str, Any]:
    last_review: dict[str, Any] | None = None
    for candidate in _provider_candidates(provider):
        if _provider_key(candidate) in PROVIDER_BLOCKLIST:
            continue
        review = review_post(post, classification, candidate, role, policy_context=policy_context)
        if review.get("ok"):
            if candidate.model != provider.model:
                review["fallback_from_model"] = provider.model
            if candidate.key_index != provider.key_index:
                review["fallback_from_key_index"] = provider.key_index
            return review
        last_review = review
    return last_review or {
        "provider": provider.name,
        "model": provider.model,
        "key_index": provider.key_index,
        "role": role,
        "category": "unknown",
        "confidence": 0,
        "safety_flags": [],
        "rationale": "AI review unavailable: all configured model candidates were skipped.",
        "tavily_context": policy_context,
        "should_override": False,
        "ok": False,
    }


def run_ai_reviews(post: dict[str, Any], classification: dict[str, Any], enabled: bool) -> list[dict[str, Any]]:
    policy = ai_review_policy(classification, enabled)
    if not policy["eligible"]:
        return []

    reasoner, checker = configured_providers()
    policy_context = _policy_context_for_review(classification)
    reviews: list[dict[str, Any]] = []
    if reasoner:
        reviews.append(_review_with_fallback(post, classification, reasoner, "reasoner", policy_context))
    if checker:
        already_used = reasoner and _provider_key(checker) == _provider_key(reasoner)
        if not already_used:
            reviews.append(_review_with_fallback(post, classification, checker, "checker", policy_context))
    return reviews


def reconcile_classification(classification: dict[str, Any], ai_reviews: list[dict[str, Any]]) -> dict[str, Any]:
    final = dict(classification)
    notes = list(final.get("rationale", []))

    successful = [review for review in ai_reviews if review.get("ok")]
    if not successful:
        final["ai_reconciled"] = False
        return final

    for review in successful:
        if review.get("category") == "safety_escalation" or review.get("safety_flags"):
            final["category"] = "safety_escalation"
            final["confidence"] = max(float(final.get("confidence", 0)), float(review.get("confidence", 0)))
            final["safety_flags"] = sorted(set(final.get("safety_flags", []) + review.get("safety_flags", [])))
            notes.append(f"AI {review['role']} escalated: {review.get('rationale')}")
            final["ai_reconciled"] = True
            final["rationale"] = notes
            return final

    current_category = final.get("category")
    current_confidence = float(final.get("confidence") or 0)

    votes: dict[str, list[dict[str, Any]]] = {}
    for review in successful:
        votes.setdefault(str(review.get("category")), []).append(review)

    # Resolve "unknown" when any reviewer is confident enough to call it.
    if current_category == "unknown":
        for category, category_reviews in votes.items():
            if category in CATEGORIES and category != "unknown" and len(category_reviews) >= 1:
                best = max(category_reviews, key=lambda item: float(item.get("confidence", 0)))
                if float(best.get("confidence", 0)) >= 0.7:
                    final["category"] = category
                    final["confidence"] = float(best.get("confidence", 0))
                    notes.append(f"AI resolved unknown as {category}: {best.get('rationale')}")
                    final["ai_reconciled"] = True
                    break

    # Cross-reviewer override: when every successful reviewer agrees on a
    # different category AND each flagged should_override AND the rules had
    # weak confidence, accept the AI's category. Both reviewers must agree —
    # a single overrider can't flip a confident rule-based call.
    if not final.get("ai_reconciled") and len(successful) >= 2 and current_category != "unknown":
        agreed_cat = str(successful[0].get("category"))
        if (
            agreed_cat in CATEGORIES
            and agreed_cat not in {"unknown", current_category}
            and all(str(r.get("category")) == agreed_cat for r in successful)
            and all(bool(r.get("should_override")) for r in successful)
        ):
            min_ai_conf = min(float(r.get("confidence") or 0) for r in successful)
            if min_ai_conf >= 0.75 and current_confidence < 0.75:
                final["category"] = agreed_cat
                final["confidence"] = min_ai_conf
                notes.append(
                    f"AI reviewers unanimously overrode {current_category} → {agreed_cat} "
                    f"(min_conf={min_ai_conf:.2f} vs rules={current_confidence:.2f})"
                )
                final["ai_reconciled"] = True

    final["rationale"] = notes
    final.setdefault("ai_reconciled", False)
    return final
