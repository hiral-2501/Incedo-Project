"""Tests for multi-format document extraction and chunking."""

import json
from app.ingestion.extractors import extract_segments, normalize_text
from app.ingestion.chunker import chunk_segments


def test_normalize_text():
    raw = "Hello   world\r\n\r\n\r\nLine   two  "
    assert normalize_text(raw) == "Hello world\n\nLine two"


def test_extract_markdown_and_chunk():
    content = b"# Policy\n\nAll services require 85% coverage.\n\n## SLA\n\nSeverity 1 is 15 minutes."
    segments = extract_segments(content, "policy.md")
    assert len(segments) == 1
    chunks = chunk_segments(
        segments=segments,
        document_id="doc_test1",
        filename="policy.md",
        file_type="md",
        collection="engineering",
        upload_timestamp="2026-11-26T00:00:00Z",
        chunk_size=120,
        chunk_overlap=20,
    )
    assert len(chunks) >= 1
    assert chunks[0].metadata["filename"] == "policy.md"
    assert chunks[0].metadata["collection"] == "engineering"


def test_extract_csv_and_json():
    csv_bytes = b"name,role,score\nAlice,Engineer,95\nBob,Architect,98\n"
    csv_segs = extract_segments(csv_bytes, "team.csv")
    assert len(csv_segs) == 1
    assert "Alice" in csv_segs[0].text
    assert "role: Engineer" in csv_segs[0].text

    json_bytes = json.dumps({"system": "Incedo RAG", "metrics": {"latency_ms": 120}}).encode("utf-8")
    json_segs = extract_segments(json_bytes, "arch.json")
    assert len(json_segs) == 1
    assert "metrics.latency_ms: 120" in json_segs[0].text
