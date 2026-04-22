from __future__ import annotations

import json
import sys
import urllib.error
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from ai_clients import _provider_from_env, _review_with_fallback
from classifier import classify_post
from intel import fetch_policy_intel, integration_status
from utils import load_env_file


def check_groq() -> dict[str, Any]:
    provider = _provider_from_env("groq")
    status = integration_status().get("groq", {})
    if not provider:
        return {"configured": False, "ok": False, "message": "No Groq API keys are configured."}

    post = {
        "post_id": "integration_check",
        "platform": "X",
        "content": "Can someone explain the support program for OncoRelief?",
        "source_theme": "affordability",
        "source_sentiment": "neutral",
        "source_severity": "low",
    }
    classification = classify_post(post)
    review = _review_with_fallback(
        post,
        classification,
        provider,
        "integration_check",
        {
            "enabled": False,
            "source": "integration-check",
            "answer": "Integration check context.",
            "guidance": [],
            "results": [],
        },
    )
    return {
        "configured": True,
        "ok": bool(review.get("ok")),
        "provider": review.get("provider"),
        "model": review.get("model"),
        "key_index": review.get("key_index"),
        "fallback_from_key_index": review.get("fallback_from_key_index"),
        "keys_configured": status.get("keys_configured", 0),
        "message": review.get("rationale") if not review.get("ok") else "Groq returned a valid JSON review.",
    }


def check_tavily() -> dict[str, Any]:
    status = integration_status().get("tavily", {})
    if not status.get("configured"):
        return {"configured": False, "ok": False, "message": "TAVILY_API_KEY is not configured."}

    try:
        result = fetch_policy_intel(
            query="pharma social media adverse event escalation best practices",
            max_results=1,
        )
    except urllib.error.URLError as exc:
        return {"configured": True, "ok": False, "message": str(exc)}

    return {
        "configured": True,
        "ok": result.get("source") == "tavily",
        "source": result.get("source"),
        "message": result.get("answer"),
        "results": len(result.get("results") or []),
    }


def main() -> int:
    load_env_file()
    result = {
        "groq": check_groq(),
        "tavily": check_tavily(),
        "note": "Secrets are intentionally not printed.",
    }
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
