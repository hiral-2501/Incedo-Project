"""Integration tests for FastAPI endpoints using TestClient and offline fallback providers."""

import os
from fastapi.testclient import TestClient

# Force fast deterministic local providers during unit tests
os.environ["EMBEDDING_PROVIDER"] = "local_tfidf"
os.environ["LLM_PROVIDER"] = "fallback"

from app.core.config import settings

settings.EMBEDDING_PROVIDER = "local_tfidf"
settings.LLM_PROVIDER = "fallback"

from app.main import app


client = TestClient(app)


def _get_auth_headers(username: str = "admin", password: str = "incedo-admin-2026") -> dict:
    resp = client.post("/api/auth/login", json={"username": username, "password": password})
    assert resp.status_code == 200
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_health_endpoint():
    resp = client.get("/api/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "healthy"
    assert "vector_db" in data


def test_rbac_protection():
    # Unauthenticated request should fail
    resp = client.get("/api/documents")
    assert resp.status_code == 401

    # Viewer cannot upload documents
    viewer_headers = _get_auth_headers("viewer", "incedo-viewer-2026")
    resp = client.post(
        "/api/documents/upload",
        headers=viewer_headers,
        files={"files": ("test.txt", b"hello world", "text/plain")},
    )
    assert resp.status_code == 403


def test_upload_search_chat_and_delete_flow():
    headers = _get_auth_headers()

    # Upload a document
    content = b"Incedo FinOps Policy Advisor achieved 95.1% RAG accuracy in Q3 2026."
    up_resp = client.post(
        "/api/documents/upload",
        headers=headers,
        data={"collection": "engineering", "chunk_size": "500", "chunk_overlap": "50"},
        files={"files": ("test_finops.txt", content, "text/plain")},
    )
    assert up_resp.status_code == 200
    up_data = up_resp.json()
    assert len(up_data["uploaded"]) == 1
    doc_id = up_data["uploaded"][0]["document_id"]

    # Duplicate upload should be skipped
    dup_resp = client.post(
        "/api/documents/upload",
        headers=headers,
        data={"collection": "engineering"},
        files={"files": ("test_finops.txt", content, "text/plain")},
    )
    assert dup_resp.status_code == 200
    assert "test_finops.txt" in dup_resp.json()["duplicates_skipped"]

    # Knowledge search
    search_resp = client.post(
        "/api/knowledge/search",
        headers=headers,
        json={"query": "FinOps Policy Advisor accuracy", "top_k": 3},
    )
    assert search_resp.status_code == 200
    assert len(search_resp.json()["results"]) >= 1

    # RAG chat
    chat_resp = client.post(
        "/api/chat",
        headers=headers,
        json={"query": "What accuracy did FinOps Policy Advisor achieve?", "session_id": "test-sess"},
    )
    assert chat_resp.status_code == 200
    chat_data = chat_resp.json()
    assert chat_data["grounded"] is True
    assert len(chat_data["citations"]) >= 1

    # Monitoring metrics
    mon_resp = client.get("/api/monitoring/metrics", headers=headers)
    assert mon_resp.status_code == 200
    assert mon_resp.json()["total_queries"] >= 1

    # Delete document
    del_resp = client.delete(f"/api/documents/{doc_id}", headers=headers)
    assert del_resp.status_code == 200
    assert del_resp.json()["status"] == "deleted"
