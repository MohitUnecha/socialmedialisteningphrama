from __future__ import annotations

import json
import os
from pathlib import Path
import ssl
import urllib.error
import urllib.request
from typing import Any


DEFAULT_INTEL_QUERY = (
    "pharma social media adverse event escalation medical legal regulatory "
    "response moderation best practices"
)

LOCAL_GUIDANCE = [
    "Do not auto-publish adverse event, harm, or legal-threat content.",
    "Use only pre-approved response copy for low-risk categories.",
    "Keep the source post, category, routing reason, and timestamp in the audit trail.",
    "Escalate unknown or ambiguous medical claims for human review.",
]


def tavily_api_keys() -> list[str]:
    keys: list[str] = []
    for name in ("TAVILY_API_KEY", "TAVILY_API_KEY_2", "TAVILY_API_KEY_3"):
        value = os.getenv(name, "").strip()
        if value and value not in keys:
            keys.append(value)

    raw_keys = os.getenv("TAVILY_API_KEYS", "").strip()
    for value in raw_keys.replace("\n", ",").replace(";", ",").split(","):
        key = value.strip()
        if key and key not in keys:
            keys.append(key)
    return keys


def groq_api_keys() -> list[str]:
    keys: list[str] = []
    for name in ("GROQ_API_KEY", "GROQ_API_KEY_2", "GROQ_API_KEY_3"):
        value = os.getenv(name, "").strip()
        if value and value not in keys:
            keys.append(value)

    raw_keys = os.getenv("GROQ_API_KEYS", "").strip()
    for value in raw_keys.replace("\n", ",").replace(";", ",").split(","):
        key = value.strip()
        if key and key not in keys:
            keys.append(key)
    return keys


def _drive_review_queue() -> dict[str, str]:
    url = os.getenv("DRIVE_REVIEW_QUEUE_URL", "https://sheets.new").strip()
    title = os.getenv("DRIVE_REVIEW_QUEUE_TITLE", "Create a reviewer Sheet in your Google account").strip()
    return {"title": title, "url": url}


def integration_status() -> dict[str, Any]:
    drive_queue = _drive_review_queue()
    groq_keys = groq_api_keys()
    tavily_keys = tavily_api_keys()
    return {
        "groq": {
            "configured": bool(groq_keys),
            "model": os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile"),
            "role": "Groq safety reviewer",
            "review_mode": os.getenv("AI_REVIEW_MODE", "selective"),
            "keys_configured": len(groq_keys),
        },
        "tavily": {
            "configured": bool(tavily_keys),
            "model": "Tavily Search API",
            "role": "external policy intel",
            "keys_configured": len(tavily_keys),
        },
        "google_drive": {
            "configured": True,
            "model": "Google Apps Script Web App",
            "role": "No Google Cloud setup; creates or updates a Sheet in the user's Drive after the in-app wizard",
            "url": drive_queue["url"],
            "title": drive_queue["title"],
            "setup": "Paste the bundled Apps Script into script.google.com, deploy as Web App, then paste the Web App URL into this app.",
        },
    }


def _clean_result(result: dict[str, Any]) -> dict[str, Any]:
    return {
        "title": str(result.get("title") or "Untitled")[:160],
        "url": str(result.get("url") or ""),
        "content": str(result.get("content") or "")[:500],
        "score": result.get("score"),
    }


def _ssl_context() -> ssl.SSLContext:
    try:
        import certifi

        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl.create_default_context()


def fetch_policy_intel(query: str | None = None, max_results: int | None = None) -> dict[str, Any]:
    api_keys = tavily_api_keys()
    resolved_query = (query or DEFAULT_INTEL_QUERY).strip() or DEFAULT_INTEL_QUERY
    resolved_max = max_results or int(os.getenv("TAVILY_MAX_RESULTS", "5") or "5")
    resolved_max = max(1, min(resolved_max, 8))

    if not api_keys:
        return {
            "configured": False,
            "source": "local",
            "query": resolved_query,
            "answer": "Tavily is not configured. Showing built-in POC guidance.",
            "guidance": LOCAL_GUIDANCE,
            "results": [],
        }

    payload = {
        "query": resolved_query,
        "topic": "general",
        "search_depth": "basic",
        "include_answer": "basic",
        "include_raw_content": False,
        "include_images": False,
        "max_results": resolved_max,
    }

    errors: list[str] = []
    for index, api_key in enumerate(api_keys, start=1):
        request = urllib.request.Request(
            "https://api.tavily.com/search",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )

        try:
            with urllib.request.urlopen(request, timeout=25, context=_ssl_context()) as response:
                data = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            errors.append(f"key {index}: HTTP {exc.code}")
            continue
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            errors.append(f"key {index}: {exc}")
            continue

        return {
            "configured": True,
            "source": "tavily",
            "query": data.get("query") or resolved_query,
            "answer": data.get("answer") or "Tavily returned source results for review.",
            "guidance": LOCAL_GUIDANCE,
            "results": [_clean_result(result) for result in data.get("results", [])],
            "response_time": data.get("response_time"),
            "key_index": index,
            "keys_configured": len(api_keys),
        }

    return {
        "configured": True,
        "source": "local-fallback",
        "query": resolved_query,
        "answer": f"Tavily request failed for all configured keys, so local guidance is shown: {'; '.join(errors)}",
        "guidance": LOCAL_GUIDANCE,
        "results": [],
        "keys_configured": len(api_keys),
    }
