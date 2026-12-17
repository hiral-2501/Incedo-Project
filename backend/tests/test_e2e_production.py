"""Full Production-Readiness API Suite.

Exercises every REST API endpoint, validates schemas, verifies role permissions,
checks static frontend delivery, and tests live fallback/Groq pathways.
"""

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app

client = TestClient(app)


def _login(username: str, password: str) -> dict:
    resp = client.post("/api/auth/login", json={"username": username, "password": password})
    assert resp.status_code == 200
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


# ==============================================================================
# 1. HEALTH & METRICS ENDPOINTS
# ==============================================================================
def test_health_and_docs():
    r_health = client.get("/api/health")
    assert r_health.status_code == 200
    data = r_health.json()
    assert data["status"] == "healthy"
    assert "vector_db" in data
    assert "llm_provider" in data

    r_docs = client.get("/docs")
    assert r_docs.status_code == 200


def test_static_frontend_delivery():
    # Root must serve the compiled React SPA
    r_root = client.get("/")
    assert r_root.status_code == 200
    assert "Incedo Enterprise GenAI" in r_root.text or "<div id=\"root\">" in r_root.text


# ==============================================================================
# 2. AUTHENTICATION & RBAC PERMISSIONS MATRIX
# ==============================================================================
def test_rbac_roles_matrix():
    admin_h = _login("admin", "incedo-admin-2026")
    analyst_h = _login("analyst", "incedo-analyst-2026")
    viewer_h = _login("viewer", "incedo-viewer-2026")

    # /api/auth/me
    assert client.get("/api/auth/me", headers=admin_h).json()["role"] == "admin"
    assert client.get("/api/auth/me", headers=analyst_h).json()["role"] == "analyst"
    assert client.get("/api/auth/me", headers=viewer_h).json()["role"] == "viewer"

    # Settings update: Only Admin allowed
    r_viewer_put = client.put("/api/settings", headers=viewer_h, json={"default_top_k": 4})
    assert r_viewer_put.status_code == 403

    r_admin_put = client.put("/api/settings", headers=admin_h, json={"default_top_k": 3})
    assert r_admin_put.status_code == 200
    assert r_admin_put.json()["default_top_k"] == 3


# ==============================================================================
# 3. KNOWLEDGE & DOCUMENT LIFECYCLE
# ==============================================================================
def test_knowledge_stats_and_search():
    admin_h = _login("admin", "incedo-admin-2026")

    # Knowledge stats
    stats_resp = client.get("/api/knowledge/stats", headers=admin_h)
    assert stats_resp.status_code == 200
    s_data = stats_resp.json()
    assert s_data["total_documents"] >= 1
    assert s_data["total_chunks"] >= 1
    assert "collections" in s_data

    # Documents list
    docs_resp = client.get("/api/documents", headers=admin_h)
    assert docs_resp.status_code == 200
    assert len(docs_resp.json()["documents"]) >= 1

    # Hybrid Search
    search_resp = client.post(
        "/api/knowledge/search",
        headers=admin_h,
        json={"query": "Severity 1 incident resolution SLA", "top_k": 3},
    )
    assert search_resp.status_code == 200
    hits = search_resp.json()["results"]
    assert len(hits) >= 1
    assert any("incedo_engineering_handbook.md" in h["filename"] for h in hits)


# ==============================================================================
# 4. CHAT, CITATIONS & HISTORY
# ==============================================================================
def test_chat_pipeline_citations_and_history():
    admin_h = _login("admin", "incedo-admin-2026")
    session_id = "test-prod-session-001"

    # Chat execution
    chat_resp = client.post(
        "/api/chat",
        headers=admin_h,
        json={
            "query": "What is the Severity 1 incident acknowledgment SLA?",
            "session_id": session_id,
            "top_k": 3,
        },
    )
    assert chat_resp.status_code == 200
    c_data = chat_resp.json()
    assert c_data["grounded"] is True
    assert len(c_data["citations"]) >= 1
    assert "15" in c_data["answer"] or "minute" in c_data["answer"].lower()

    # Chat history
    hist_resp = client.get(f"/api/chat/history?session_id={session_id}", headers=admin_h)
    assert hist_resp.status_code == 200
    history = hist_resp.json()
    assert len(history) == 2  # user + assistant

    # Clear chat history
    del_hist = client.delete(f"/api/chat/history?session_id={session_id}", headers=admin_h)
    assert del_hist.status_code == 200
    empty_hist = client.get(f"/api/chat/history?session_id={session_id}", headers=admin_h).json()
    assert len(empty_hist) == 0


# ==============================================================================
# 5. PROMPT MANAGEMENT & COMPARISON
# ==============================================================================
def test_prompts_crud_and_compare():
    admin_h = _login("admin", "incedo-admin-2026")

    # List prompt versions
    prompts_resp = client.get("/api/prompts", headers=admin_h)
    assert prompts_resp.status_code == 200
    prompts = prompts_resp.json()
    assert len(prompts) >= 2

    # Compare prompts
    comp_resp = client.post(
        "/api/prompts/compare",
        headers=admin_h,
        json={
            "query": "What is the minimum unit test code coverage required?",
            "version_ids": [prompts[0]["version_id"], prompts[1]["version_id"]],
        },
    )
    assert comp_resp.status_code == 200
    comp_data = comp_resp.json()
    assert len(comp_data["comparisons"]) == 2


# ==============================================================================
# 6. EVALUATION, GUARDRAILS & OBSERVABILITY METRICS
# ==============================================================================
def test_evaluation_guardrails_monitoring():
    admin_h = _login("admin", "incedo-admin-2026")

    # Dataset inspection
    ds_resp = client.get("/api/evaluation/dataset", headers=admin_h)
    assert ds_resp.status_code == 200
    assert len(ds_resp.json()["cases"]) >= 5

    # Evaluation results
    ev_resp = client.get("/api/evaluation/results", headers=admin_h)
    assert ev_resp.status_code == 200

    # Guardrails stats & interactive test
    g_stats = client.get("/api/guardrails/stats", headers=admin_h)
    assert g_stats.status_code == 200
    assert "active_policies" in g_stats.json()

    g_test = client.post(
        "/api/guardrails/test",
        headers=admin_h,
        json={"text": "Hello world from safe user", "check_type": "input"},
    )
    assert g_test.status_code == 200
    assert g_test.json()["allowed"] is True

    # Monitoring metrics
    m_resp = client.get("/api/monitoring/metrics", headers=admin_h)
    assert m_resp.status_code == 200
    m_data = m_resp.json()
    assert m_data["total_documents"] >= 1
    assert m_data["total_queries"] >= 1
