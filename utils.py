from __future__ import annotations

import json
import logging
import os
import re
import shutil
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parent
DATA_PATH = ROOT / "data" / "synthetic_posts.json"
RESPONSE_BANK_PATH = ROOT / "response_bank" / "responses.json"
OUTPUT_ROOT = ROOT / "output"
LOG_ROOT = ROOT / "logs"

# Tracks when outputs were last reset — only files written AFTER this timestamp
# are returned by list_output_files(). Set to startup time so old files are hidden.
_output_reset_time: float = time.time()

# Session gate: the UI should show an empty state until the user kicks off a run
# in this server session. Flipped True by mark_run_started(), back to False by
# reset_outputs(). list_output_files() honours it so /api/state stays blank
# on first page load.
_has_run: bool = False


def mark_run_started() -> None:
    global _has_run
    _has_run = True


def has_run() -> bool:
    return _has_run

PLATFORM_DIRS = {
    "x": "X",
    "twitter": "X",
    "facebook": "Facebook",
    "instagram": "Instagram",
    "reddit": "Reddit",
}


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def read_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=False)
        handle.write("\n")


def ensure_output_dirs() -> None:
    for folder in ["Instagram", "Facebook", "X", "Reddit", "Escalations"]:
        (OUTPUT_ROOT / folder).mkdir(parents=True, exist_ok=True)
        keep = OUTPUT_ROOT / folder / ".gitkeep"
        if not keep.exists():
            keep.touch()
    LOG_ROOT.mkdir(parents=True, exist_ok=True)


def reset_outputs() -> None:
    global _output_reset_time, _has_run
    ensure_output_dirs()
    # Advance the reset clock FIRST so any undeletable old files are excluded
    _output_reset_time = time.time()
    _has_run = False
    # Iterate all subfolders dynamically so nothing is missed (e.g. Unknown)
    if OUTPUT_ROOT.exists():
        for target in OUTPUT_ROOT.iterdir():
            if not target.is_dir():
                continue
            for child in target.iterdir():
                if child.name == ".gitkeep":
                    continue
                try:
                    if child.is_dir():
                        shutil.rmtree(child)
                    else:
                        child.unlink()
                except (PermissionError, OSError):
                    # Mounted filesystem may not allow deletion — the timestamp
                    # filter in list_output_files() will hide these stale files.
                    pass
    # Also wipe log files so no trace of prior runs leaks into the next session.
    # Close existing handlers first so the next run reopens a fresh file.
    logger = logging.getLogger("triage_agent")
    for handler in list(logger.handlers):
        try:
            handler.close()
        except Exception:
            pass
        logger.removeHandler(handler)
    if LOG_ROOT.exists():
        for log_file in LOG_ROOT.iterdir():
            if log_file.name == ".gitkeep" or not log_file.is_file():
                continue
            try:
                log_file.unlink()
            except (PermissionError, OSError):
                pass


def setup_logging() -> logging.Logger:
    ensure_output_dirs()
    logger = logging.getLogger("triage_agent")
    logger.setLevel(logging.INFO)
    logger.propagate = False

    if not logger.handlers:
        formatter = logging.Formatter("%(asctime)s %(levelname)s %(message)s")

        stream = logging.StreamHandler()
        stream.setFormatter(formatter)
        logger.addHandler(stream)

        file_handler = logging.FileHandler(LOG_ROOT / "triage.log", encoding="utf-8")
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)

    return logger


def normalize_platform(platform: str | None) -> str:
    value = (platform or "unknown").strip().lower()
    return PLATFORM_DIRS.get(value, value.title() if value else "Unknown")


def safe_filename(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_.-]+", "_", value.strip())
    return cleaned.strip("._") or "post"


# Upper bound for ingested post content. Anything longer is a pasted article,
# not a social media post — clip to keep regex, AI calls, and storage bounded.
_MAX_CONTENT_CHARS = 8000


def normalize_post(raw: dict[str, Any], index: int = 0) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raw = {}
    post_id = str(raw.get("post_id") or raw.get("id") or f"post_{index + 1:04d}")
    platform = normalize_platform(str(raw.get("platform") or "unknown"))
    content = str(raw.get("content") or raw.get("text") or raw.get("body") or "").strip()
    if len(content) > _MAX_CONTENT_CHARS:
        content = content[:_MAX_CONTENT_CHARS].rstrip() + "…"
    timestamp = str(raw.get("timestamp") or raw.get("created_at") or "")

    normalized = {
        "post_id": post_id,
        "platform": platform,
        "timestamp": timestamp,
        "content": content,
        "drug": raw.get("drug") or "OncoRelief",
        "disease": raw.get("disease") or "Lung Cancer",
        "author": raw.get("author"),
        "handle": raw.get("handle"),
        "source_theme": raw.get("theme"),
        "source_subtheme": raw.get("subtheme"),
        "source_sentiment": raw.get("sentiment"),
        "source_intent": raw.get("intent"),
        "source_severity": raw.get("severity"),
        "metrics": raw.get("metrics") or {},
        "raw": raw,
    }
    return normalized


# Authors that represent our own company — skip their posts (we don't respond to ourselves)
_OWN_AUTHORS = {"asteron pharma", "asteron biotherapeutics", "asteron"}


def _is_own_post(raw: dict[str, Any]) -> bool:
    """Return True if this post was authored by our own company."""
    if not isinstance(raw, dict):
        return False
    author = str(raw.get("author") or raw.get("handle") or "").strip().lower()
    return any(own in author for own in _OWN_AUTHORS)


def load_posts(path: Path = DATA_PATH, limit: int | None = None) -> list[dict[str, Any]]:
    records = read_json(path)
    if not isinstance(records, list):
        raise ValueError(f"Input file must contain a JSON array: {path}")
    # Drop non-dict rows and our own company's posts before normalization
    external = [r for r in records if isinstance(r, dict) and not _is_own_post(r)]
    posts = [normalize_post(record, index) for index, record in enumerate(external)]
    return posts[:limit] if limit else posts


def load_response_bank(path: Path = RESPONSE_BANK_PATH) -> dict[str, dict[str, Any]]:
    bank = read_json(path)
    if not isinstance(bank, dict):
        raise ValueError(f"Response bank must be a JSON object: {path}")
    return bank


def list_output_files() -> list[dict[str, Any]]:
    ensure_output_dirs()
    # Keep the dashboard empty until the user actually runs something this session
    if not _has_run:
        return []
    files: list[dict[str, Any]] = []
    for folder in sorted(OUTPUT_ROOT.iterdir()):
        if not folder.is_dir():
            continue
        for path in sorted(folder.glob("*.json")):
            # Skip files written before the last reset (handles undeletable mounts)
            try:
                if path.stat().st_mtime < _output_reset_time:
                    continue
            except OSError:
                continue
            try:
                payload = read_json(path)
            except json.JSONDecodeError:
                payload = {}
            if isinstance(payload, dict):
                try:
                    rel = str(path.relative_to(ROOT))
                except ValueError:
                    rel = path.name
                payload.setdefault("output_path", rel)
            files.append(
                {
                    "folder": folder.name,
                    "file": path.name,
                    "path": str(path),
                    "payload": payload,
                }
            )
    return files


def env_flag(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def load_env_file(path: Path = ROOT / ".env") -> None:
    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value
