#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree


TEXT_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}t"


def extract_text_from_docx(path: Path) -> str:
    with zipfile.ZipFile(path) as archive:
        xml = archive.read("word/document.xml")
    root = ElementTree.fromstring(xml)
    parts = [node.text or "" for node in root.iter(TEXT_NS)]
    return "".join(parts)


def extract_json_array(text: str) -> list[dict]:
    start = text.find("[")
    end = text.rfind("]")
    if start == -1 or end == -1 or end <= start:
        raise ValueError("Could not find a JSON array in the DOCX text")

    raw = text[start : end + 1]
    raw = raw.replace("\u201c", '"').replace("\u201d", '"').replace("\u2019", "'")
    raw = re.sub(r",\s*]", "]", raw)
    data = json.loads(raw)
    if not isinstance(data, list):
        raise ValueError("DOCX JSON payload must be an array")
    return data


def normalize_records(records: list[dict], drug: str, disease: str) -> list[dict]:
    normalized = []
    for index, record in enumerate(records):
        item = dict(record)
        item.setdefault("post_id", f"post_{index + 1:04d}")
        item.setdefault("content", item.get("text", ""))
        item.setdefault("timestamp", item.get("created_at", ""))
        item.setdefault("drug", drug)
        item.setdefault("disease", disease)
        normalized.append(item)
    return normalized


def main() -> int:
    parser = argparse.ArgumentParser(description="Extract synthetic social posts from a DOCX JSON payload.")
    parser.add_argument("source", type=Path)
    parser.add_argument("--output", type=Path, default=Path("data/synthetic_posts.json"))
    parser.add_argument("--drug", default="OncoRelief")
    parser.add_argument("--disease", default="Lung Cancer")
    args = parser.parse_args()

    text = extract_text_from_docx(args.source)
    records = normalize_records(extract_json_array(text), drug=args.drug, disease=args.disease)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8") as handle:
        json.dump(records, handle, indent=2, ensure_ascii=False)
        handle.write("\n")
    print(f"Wrote {len(records)} posts to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

