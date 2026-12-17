"""Failure, recovery, and self-diagnosis regression tests."""

import os
from unittest.mock import patch

from fastapi.testclient import TestClient

os.environ["EMBEDDING_PROVIDER"] = "local_tfidf"
os.environ["LLM_PROVIDER"] = "fallback"

from app.core.config import settings

settings.EMBEDDING_PROVIDER = "local_tfidf"
settings.LLM_PROVIDER = "fallback"

from app.core.diagnose import run_diagnostics
from app.evaluation.runner import evaluation_runner
from app.ingestion.pipeline import ingest_file
from app.main import app
from app.rag.llm_provider import LLMProvider

client = TestClient(app)


def _admin_headers() -> dict:
    resp = client.post("/api/auth/login", json={"username": "admin", "password": "incedo-admin-2026"})
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_diagnostics_cli_passes():
    assert run_diagnostics() == 0


def test_empty_and_unsupported_file_rejection():
    headers = _admin_headers()
    resp = client.post(
        "/api/documents/upload",
        headers=headers,
        files=[
            ("files", ("empty.txt", b"", "text/plain")),
            ("files", ("bad.exe", b"MZ\x90\x00", "application/octet-stream")),
        ],
    )
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["uploaded"]) == 0
    assert len(data["errors"]) == 2


def test_ingestion_cleanup_on_embedding_failure():
    before_files = set(settings.UPLOADS_DIR.iterdir())
    with patch("app.ingestion.pipeline.embedding_provider.embed_texts", side_effect=RuntimeError("Simulated embed error")):
        try:
            ingest_file(b"Valid text for failure recovery test.", "recovery_probe.txt", collection="default")
            assert False, "Expected RuntimeError"
        except RuntimeError as exc:
            assert "Embedding generation failed" in str(exc)
    after_files = set(settings.UPLOADS_DIR.iterdir())
    # Ensure no orphan file was left behind in data/uploads/
    assert after_files == before_files


def test_llm_unavailable_falls_back_gracefully():
    provider = LLMProvider()
    with patch.object(settings, "LLM_PROVIDER", "groq"), patch.object(settings, "GROQ_API_KEY", "gsk_invalid_test_key_12345"):
        with patch.object(provider, "_call_openai_compatible", side_effect=RuntimeError("Simulated API outage")):
            res = provider.generate(
                system_prompt="System",
                user_prompt="User",
                retrieved_chunks=[{"text": "Incedo SLA is 15 minutes."}],
            )
            assert res.provider == "fallback"
            assert "15 minutes" in res.text
            assert res.error is not None


def test_empty_retrieval_returns_insufficient_context():
    headers = _admin_headers()
    resp = client.post(
        "/api/chat",
        headers=headers,
        json={"query": "zzzzqqqqxxxx nonexistent quantum unicorn recipe 99999"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["insufficient_context"] is True
    assert "cannot find sufficient supporting information" in data["answer"].lower()


def test_malformed_api_requests():
    headers = _admin_headers()
    r1 = client.post("/api/chat", headers=headers, json={"query": ""})
    assert r1.status_code == 422

    r2 = client.post("/api/knowledge/search", headers=headers, json={"query": "test", "top_k": 999})
    assert r2.status_code == 422


def test_evaluation_export_requires_auth_and_works_with_token():
    runs = evaluation_runner.list_results()
    if not runs:
        return
    run_id = runs[0].run_id
    r_unauth = client.get(f"/api/evaluation/results/{run_id}/export?format=csv")
    assert r_unauth.status_code == 401

    headers = _admin_headers()
    r_csv = client.get(f"/api/evaluation/results/{run_id}/export?format=csv", headers=headers)
    assert r_csv.status_code == 200
    assert "case_id" in r_csv.text
