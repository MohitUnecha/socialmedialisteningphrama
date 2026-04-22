"""
Google Sheets integration — zero Google Cloud Console setup required.

How it works:
  The user pastes one block of Google Apps Script code into script.google.com,
  clicks Deploy → Web App, and pastes the URL back into this app.
  That's it. No OAuth client IDs, no client secrets, no Google Cloud project.

  The Apps Script runs under the user's own Google account and creates/updates
  a Sheet in their Drive every time triage runs.

Endpoints consumed by app.py:
  GET  /api/google/status      → connection state + sheet URL
  GET  /api/google/script      → the Apps Script code to paste
  POST /api/google/save-url    → body: {"url": "..."} — saves the Web App URL
  POST /api/google/sync        → pushes current sheet tabs to the Web App
  POST /api/google/disconnect  → clears the saved URL + sheet state
"""
from __future__ import annotations

import json
import os
import ssl
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT             = Path(__file__).parent
SHEET_STATE_PATH = ROOT / ".google_sheet_state.json"

# ── Persisted config ──────────────────────────────────────────────────────────

def _load_state() -> dict[str, Any]:
    if SHEET_STATE_PATH.exists():
        try:
            return json.loads(SHEET_STATE_PATH.read_text())
        except Exception:
            pass
    return {}


def _save_state(state: dict[str, Any]) -> None:
    SHEET_STATE_PATH.write_text(json.dumps(state, indent=2))


def get_web_app_url() -> str | None:
    """Return the saved Apps Script Web App URL (env var takes precedence)."""
    env_url = os.getenv("APPS_SCRIPT_URL", "").strip()
    if env_url:
        return env_url
    return _load_state().get("web_app_url")


def save_web_app_url(url: str) -> None:
    state = _load_state()
    state["web_app_url"] = url.strip()
    _save_state(state)


def _extract_sheet_id(url: str) -> str | None:
    """Extract sheet ID from a Google Sheets URL like .../spreadsheets/d/<ID>/..."""
    import re
    match = re.search(r"/spreadsheets/d/([a-zA-Z0-9_-]+)", url)
    return match.group(1) if match else None


def save_target_sheet(url: str) -> dict[str, Any]:
    """Save a specific target Google Sheet URL to write to on every sync."""
    sheet_id = _extract_sheet_id(url.strip())
    if not sheet_id:
        raise ValueError("That doesn't look like a Google Sheets URL. It should contain /spreadsheets/d/<ID>")
    state = _load_state()
    state["target_sheet_url"] = url.strip()
    state["target_sheet_id"]  = sheet_id
    _save_state(state)
    return {"ok": True, "target_sheet_id": sheet_id, "target_sheet_url": url.strip()}


def get_target_sheet_id() -> str | None:
    """Return target sheet ID — env var takes precedence over saved state."""
    env_id = os.getenv("TARGET_SHEET_ID", "").strip()
    if env_id:
        return env_id
    return _load_state().get("target_sheet_id")


def is_connected() -> bool:
    return bool(get_web_app_url())


def get_status() -> dict[str, Any]:
    state          = _load_state()
    url            = get_web_app_url()
    target_url     = state.get("target_sheet_url")
    # Prefer the user's pinned sheet URL for the Open Sheet button
    effective_url  = target_url or state.get("sheet_url")
    return {
        "connected":        bool(url),
        "web_app_url":      url,
        "sheet_url":        effective_url,
        "sheet_id":         state.get("target_sheet_id") or state.get("sheet_id"),
        "sheet_title":      state.get("sheet_title", "Asteron Triage Sheet"),
        "last_sync":        state.get("last_sync"),
        "state":            "connected" if url else "idle",
    }


def disconnect() -> None:
    if SHEET_STATE_PATH.exists():
        SHEET_STATE_PATH.unlink()


# ── Apps Script code ──────────────────────────────────────────────────────────

APPS_SCRIPT_CODE = r"""// Asteron Triage → Google Sheets sync
// Paste this into script.google.com → deploy as Web App
// Execute as: Me  |  Who has access: Anyone

const PROP_KEY = 'ASTERON_SHEET_ID';

function doPost(e) {
  try {
    var payload        = JSON.parse(e.postData.contents);
    var tabs           = payload.tabs || [];
    var targetSheetId  = payload.targetSheetId || null;

    var props   = PropertiesService.getScriptProperties();
    var ss      = null;

    // 1. Try the caller-supplied target sheet first (user's specific shared sheet)
    if (targetSheetId) {
      try { ss = SpreadsheetApp.openById(targetSheetId); } catch(_) { ss = null; }
    }

    // 2. Fall back to the previously created sheet persisted in Script Properties
    if (!ss) {
      var sheetId = props.getProperty(PROP_KEY);
      if (sheetId) {
        try { ss = SpreadsheetApp.openById(sheetId); } catch(_) { ss = null; }
      }
    }

    // 3. Create a new sheet if nothing else worked
    if (!ss) {
      var title = 'Asteron Triage \u00b7 ' +
        Utilities.formatDate(new Date(), Session.getScriptTimeZone(), 'MMM d, yyyy');
      ss = SpreadsheetApp.create(title);
      props.setProperty(PROP_KEY, ss.getId());
    }

    tabs.forEach(function(tab) {
      var sheet = ss.getSheetByName(tab.name);
      if (!sheet) sheet = ss.insertSheet(tab.name);
      sheet.clearContents();
      var rows = tab.rows || [];
      if (rows.length > 0 && rows[0].length > 0) {
        sheet.getRange(1, 1, rows.length, rows[0].length).setValues(rows);
      }
    });

    // Remove the blank Sheet1 if present
    var blank = ss.getSheetByName('Sheet1');
    if (blank && ss.getSheets().length > 1) ss.deleteSheet(blank);

    return ContentService
      .createTextOutput(JSON.stringify({ ok: true, url: ss.getUrl(), id: ss.getId() }))
      .setMimeType(ContentService.MimeType.JSON);

  } catch(err) {
    return ContentService
      .createTextOutput(JSON.stringify({ ok: false, error: err.message }))
      .setMimeType(ContentService.MimeType.JSON);
  }
}

function doGet() {
  return ContentService
    .createTextOutput(JSON.stringify({ ok: true, service: 'Asteron Triage Sheets Sync' }))
    .setMimeType(ContentService.MimeType.JSON);
}
"""


# ── HTTP helper (no third-party libs) ────────────────────────────────────────

def _ssl_ctx() -> ssl.SSLContext:
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl.create_default_context()


_REDEPLOY_HINT = (
    "The Apps Script Web App returned a Google sign-in page instead of JSON. "
    "This almost always means it was deployed with the wrong access setting. "
    "Fix: open script.google.com → your project → Deploy → New deployment → "
    "Web App → set 'Execute as: Me' and 'Who has access: Anyone' → Deploy. "
    "Then paste the new URL here."
)


def _is_html(raw: str) -> bool:
    stripped = raw.lstrip()
    return stripped.startswith("<!") or stripped.lower().startswith("<html")


def _post_json(url: str, body: Any, timeout: int = 30) -> dict[str, Any]:
    data    = json.dumps(body, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=data,
        headers={
            "Content-Type": "application/json",
            # Prevent Google from redirecting to sign-in instead of 403
            "X-Requested-With": "XMLHttpRequest",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, context=_ssl_ctx(), timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
            if _is_html(raw):
                raise RuntimeError(_REDEPLOY_HINT)
            return json.loads(raw)
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        if _is_html(raw) or exc.code in (401, 403):
            raise RuntimeError(_REDEPLOY_HINT) from exc
        try:
            return json.loads(raw)
        except Exception:
            raise RuntimeError(f"Sync failed (HTTP {exc.code}). {_REDEPLOY_HINT}") from exc


# ── Sync ──────────────────────────────────────────────────────────────────────

def check_connection() -> dict[str, Any]:
    """
    Do a quick GET to the Apps Script Web App to verify it's reachable.
    Returns {"ok": True} or {"ok": False, "error": "..."}.
    """
    url = get_web_app_url()
    if not url:
        return {"ok": False, "error": "Not connected."}
    request = urllib.request.Request(url, method="GET",
                                     headers={"X-Requested-With": "XMLHttpRequest"})
    try:
        with urllib.request.urlopen(request, context=_ssl_ctx(), timeout=10) as resp:
            raw = resp.read().decode("utf-8")
            if _is_html(raw):
                return {"ok": False, "error": _REDEPLOY_HINT}
            return {"ok": True}
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        if _is_html(raw) or exc.code in (401, 403):
            return {"ok": False, "error": _REDEPLOY_HINT}
        return {"ok": False, "error": f"HTTP {exc.code}"}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def sync_sheet(tabs: list[dict[str, Any]]) -> dict[str, Any]:
    """
    POST the sheet tabs to the Apps Script Web App.
    The script creates or updates a spreadsheet in the user's Google Drive.

    Returns: {"sheet_url": ..., "sheet_id": ..., "action": "created"|"updated"}
    """
    url = get_web_app_url()
    if not url:
        raise RuntimeError(
            "Google Sheets is not connected. Paste your Apps Script Web App URL to connect."
        )

    # Build a clean payload: convert all cell values to strings
    clean_tabs = [
        {
            "name": tab["name"],
            "rows": [
                [str(cell) if cell is not None else "" for cell in row]
                for row in tab.get("rows", [])
            ],
        }
        for tab in tabs
    ]

    payload: dict[str, Any] = {"tabs": clean_tabs}
    target_id = get_target_sheet_id()
    if target_id:
        payload["targetSheetId"] = target_id

    result = _post_json(url, payload)

    if not result.get("ok"):
        raise RuntimeError(result.get("error", "Apps Script returned an error."))

    now_label  = datetime.now().strftime("%b %d, %Y %H:%M")
    sheet_url  = result.get("url", "")
    sheet_id   = result.get("id", "")

    # Infer whether it was just created or updated
    state  = _load_state()
    action = "updated" if state.get("sheet_id") == sheet_id and state.get("sheet_id") else "created"

    # Merge — never wipe target_sheet_id or other saved keys
    state.update({
        "web_app_url": url,
        "sheet_url":   sheet_url,
        "sheet_id":    sheet_id,
        "sheet_title": "Asteron Triage Sheet",
        "last_sync":   now_label,
    })
    _save_state(state)

    return {
        "ok":        True,
        "action":    action,
        "sheet_url": sheet_url,
        "sheet_id":  sheet_id,
        "last_sync": now_label,
    }
