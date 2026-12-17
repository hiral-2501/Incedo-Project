"""Prompt management, Evaluation, Guardrails, Monitoring, Settings, and Health endpoints."""

from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status

from app.core.config import settings
from app.core.security import Role, UserContext, get_current_user, require_roles
from app.embeddings.provider import embedding_provider
from app.evaluation.runner import evaluation_runner
from app.guardrails.engine import guardrails_engine
from app.monitoring.tracker import monitoring_tracker
from app.rag.llm_provider import llm_provider
from app.rag.pipeline import rag_pipeline
from app.rag.prompts import prompt_manager
from app.schemas.chat import ChatRequest
from app.schemas.common import (
    EvaluationRunRequest,
    EvaluationRunResult,
    GuardrailCheckRequest,
    GuardrailEvent,
    MonitoringMetricsResponse,
    PromptCompareRequest,
    PromptTemplateCreate,
    PromptTemplateVersion,
    RuntimeSettingsUpdate,
)
from app.vectorstore.chroma_store import vector_store

router = APIRouter(tags=["Platform Operations & Governance"])


# --- Health ---
@router.get("/api/health")
async def health_check():
    vdb_status = vector_store.health_check()
    storage_ok = all(
        d.exists() and d.is_dir()
        for d in [settings.UPLOADS_DIR, settings.PROCESSED_DIR, settings.CHROMA_DIR, settings.EVALUATION_DIR]
    )
    llm_prov = llm_provider.active_provider
    llm_configured = (
        (llm_prov == "groq" and bool(settings.GROQ_API_KEY))
        or (llm_prov == "openai" and bool(settings.OPENAI_API_KEY))
        or llm_prov == "fallback"
    )
    warnings = []
    if settings.LLM_PROVIDER == "groq" and not settings.GROQ_API_KEY:
        warnings.append("GROQ_API_KEY is not set; using grounded extractive fallback.")
    if settings.LLM_PROVIDER == "openai" and not settings.OPENAI_API_KEY:
        warnings.append("OPENAI_API_KEY is not set; using grounded extractive fallback.")
    if len(settings.JWT_SECRET.encode("utf-8")) < 32:
        warnings.append("JWT_SECRET is shorter than 32 bytes (RFC 7518 recommends >= 256 bits).")

    app_status = "healthy" if (vdb_status == "healthy" and storage_ok) else "degraded"
    return {
        "status": app_status,
        "app_name": settings.APP_NAME,
        "vector_db": vdb_status,
        "storage_ok": storage_ok,
        "llm_provider": llm_prov,
        "llm_model": llm_provider.active_model,
        "llm_configured": llm_configured,
        "embedding_provider": embedding_provider.active_provider,
        "embedding_model": embedding_provider.active_model_name,
        "total_documents": len(vector_store.list_documents()),
        "total_chunks": vector_store.total_chunks(),
        "warnings": warnings,
    }


# --- Prompt Management ---
@router.get("/api/prompts", response_model=List[PromptTemplateVersion])
async def list_prompts(user: UserContext = Depends(get_current_user)):
    return prompt_manager.list_templates()


@router.post("/api/prompts", response_model=PromptTemplateVersion, status_code=status.HTTP_201_CREATED)
async def create_prompt(
    req: PromptTemplateCreate,
    user: UserContext = Depends(require_roles(Role.ADMIN, Role.ANALYST)),
):
    return prompt_manager.create_template(req)


@router.post("/api/prompts/{version_id}/activate", response_model=PromptTemplateVersion)
async def activate_prompt(
    version_id: str,
    user: UserContext = Depends(require_roles(Role.ADMIN, Role.ANALYST)),
):
    tmpl = prompt_manager.activate_template(version_id)
    if not tmpl:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Prompt version not found.")
    return tmpl


@router.post("/api/prompts/compare")
async def compare_prompts(
    req: PromptCompareRequest,
    user: UserContext = Depends(get_current_user),
):
    comparisons = []
    for ver_id in req.version_ids:
        tmpl = prompt_manager.get_by_id(ver_id)
        if not tmpl:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Prompt '{ver_id}' not found.")
        resp = rag_pipeline.run(
            ChatRequest(
                query=req.query,
                session_id=f"compare-{ver_id}",
                collection=req.collection,
                prompt_version=ver_id,
            ),
            username=user.username,
            allowed_collections=user.allowed_collections,
        )
        comparisons.append(
            {
                "version_id": ver_id,
                "name": tmpl.name,
                "answer": resp.answer,
                "citations_count": len(resp.citations),
                "latency_ms": resp.total_latency_ms,
                "token_usage": resp.token_usage,
                "constructed_prompt_preview": resp.constructed_prompt_preview,
            }
        )
    return {"query": req.query, "comparisons": comparisons}


# --- Evaluation ---
@router.get("/api/evaluation/dataset")
async def get_evaluation_dataset(
    dataset_name: str = Query(default="sample_dataset.json"),
    user: UserContext = Depends(get_current_user),
):
    try:
        return {"dataset_name": dataset_name, "cases": evaluation_runner.load_dataset(dataset_name)}
    except FileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post("/api/evaluation/run", response_model=EvaluationRunResult)
async def run_evaluation(
    req: EvaluationRunRequest,
    user: UserContext = Depends(require_roles(Role.ADMIN, Role.ANALYST)),
):
    try:
        return evaluation_runner.run_evaluation(req, username=user.username)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/api/evaluation/results", response_model=List[EvaluationRunResult])
async def get_evaluation_results(user: UserContext = Depends(get_current_user)):
    return evaluation_runner.list_results()


@router.get("/api/evaluation/results/{run_id}/export")
async def export_evaluation_result(
    run_id: str,
    format: str = Query(default="json", pattern="^(json|csv)$"),
    user: UserContext = Depends(get_current_user),
):
    run = evaluation_runner.get_run(run_id)
    if not run:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evaluation run not found.")
    if format == "csv":
        csv_data = evaluation_runner.export_csv(run_id)
        return Response(
            content=csv_data,
            media_type="text/csv",
            headers={"Content-Disposition": f"attachment; filename={run_id}.csv"},
        )
    return Response(
        content=run.model_dump_json(indent=2),
        media_type="application/json",
        headers={"Content-Disposition": f"attachment; filename={run_id}.json"},
    )


# --- Guardrails ---
@router.get("/api/guardrails/stats")
async def get_guardrail_stats(user: UserContext = Depends(get_current_user)):
    return guardrails_engine.get_stats()


@router.get("/api/guardrails/events", response_model=List[GuardrailEvent])
async def get_guardrail_events(
    limit: int = Query(default=50, ge=1, le=200),
    user: UserContext = Depends(get_current_user),
):
    return guardrails_engine.get_events(limit=limit)


@router.post("/api/guardrails/test")
async def test_guardrail(
    req: GuardrailCheckRequest,
    user: UserContext = Depends(get_current_user),
):
    if req.check_type == "output":
        res = guardrails_engine.validate_output(req.text, has_context=True, user=user.username)
    else:
        res = guardrails_engine.check_input(req.text, user=user.username)
    return {
        "allowed": res.allowed,
        "status": res.status,
        "reason": res.reason,
        "warnings": res.warnings,
    }


# --- Monitoring ---
@router.get("/api/monitoring/metrics", response_model=MonitoringMetricsResponse)
async def get_monitoring_metrics(user: UserContext = Depends(get_current_user)):
    summary = monitoring_tracker.get_summary(
        total_documents=len(vector_store.list_documents()),
        total_chunks=vector_store.total_chunks(),
    )
    return MonitoringMetricsResponse(**summary)


# --- Settings ---
@router.get("/api/settings")
async def get_settings(user: UserContext = Depends(get_current_user)):
    return {
        "app_name": settings.APP_NAME,
        "auth_enabled": settings.AUTH_ENABLED,
        "llm_provider": settings.LLM_PROVIDER,
        "active_llm_provider": llm_provider.active_provider,
        "groq_model": settings.GROQ_MODEL,
        "groq_key_configured": bool(settings.GROQ_API_KEY),
        "openai_model": settings.OPENAI_MODEL,
        "openai_key_configured": bool(settings.OPENAI_API_KEY),
        "embedding_provider": settings.EMBEDDING_PROVIDER,
        "active_embedding_provider": embedding_provider.active_provider,
        "embedding_model": settings.EMBEDDING_MODEL,
        "default_chunk_size": settings.DEFAULT_CHUNK_SIZE,
        "default_chunk_overlap": settings.DEFAULT_CHUNK_OVERLAP,
        "default_top_k": settings.DEFAULT_TOP_K,
        "default_temperature": settings.DEFAULT_TEMPERATURE,
        "enable_hybrid_search": settings.ENABLE_HYBRID_SEARCH,
        "enable_reranking": settings.ENABLE_RERANKING,
        "max_file_size_mb": settings.MAX_FILE_SIZE_MB,
    }


@router.put("/api/settings")
async def update_settings(
    req: RuntimeSettingsUpdate,
    user: UserContext = Depends(require_roles(Role.ADMIN)),
):
    if req.llm_provider in {"groq", "openai", "fallback"}:
        settings.LLM_PROVIDER = req.llm_provider  # type: ignore[assignment]
    if req.groq_model:
        settings.GROQ_MODEL = req.groq_model
    if req.openai_model:
        settings.OPENAI_MODEL = req.openai_model
    if req.embedding_provider in {"sentence_transformers", "openai", "local_tfidf"}:
        settings.EMBEDDING_PROVIDER = req.embedding_provider  # type: ignore[assignment]
    if req.embedding_model:
        settings.EMBEDDING_MODEL = req.embedding_model
    if req.default_chunk_size is not None:
        settings.DEFAULT_CHUNK_SIZE = req.default_chunk_size
    if req.default_chunk_overlap is not None:
        settings.DEFAULT_CHUNK_OVERLAP = req.default_chunk_overlap
    if req.default_top_k is not None:
        settings.DEFAULT_TOP_K = req.default_top_k
    if req.default_temperature is not None:
        settings.DEFAULT_TEMPERATURE = req.default_temperature
    if req.enable_hybrid_search is not None:
        settings.ENABLE_HYBRID_SEARCH = req.enable_hybrid_search
    if req.enable_reranking is not None:
        settings.ENABLE_RERANKING = req.enable_reranking

    return await get_settings(user=user)
