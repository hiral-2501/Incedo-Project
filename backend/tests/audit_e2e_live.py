"""Live, non-mocked end-to-end audit of the complete RAG pipeline."""

import io
import json
import sys
import time
from pathlib import Path

from docx import Document as DocxDocument
import pandas as pd

from app.core.config import settings
from app.embeddings.provider import embedding_provider
from app.evaluation.runner import evaluation_runner
from app.ingestion.chunker import chunk_segments
from app.ingestion.extractors import extract_segments
from app.ingestion.pipeline import ingest_file
from app.rag.llm_provider import llm_provider
from app.rag.pipeline import rag_pipeline
from app.rag.prompts import prompt_manager
from app.retrieval.hybrid import hybrid_retriever
from app.schemas.chat import ChatRequest
from app.schemas.common import EvaluationRunRequest
from app.vectorstore.chroma_store import vector_store


def _make_sample_docx() -> bytes:
    doc = DocxDocument()
    doc.add_heading("Incedo Cloud FinOps Guidelines", level=1)
    doc.add_paragraph("All non-production Kubernetes clusters must auto-scale down between 20:00 and 06:00 UTC.")
    table = doc.add_table(rows=2, cols=2)
    table.rows[0].cells[0].text = "Environment"
    table.rows[0].cells[1].text = "Budget Cap"
    table.rows[1].cells[0].text = "Staging"
    table.rows[1].cells[1].text = "$4,500/month"
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _make_sample_xlsx() -> bytes:
    df = pd.DataFrame([
        {"service": "Vector Gateway", "owner": "Platform AI", "sla_ms": 350},
        {"service": "Ingestion Worker", "owner": "Data Eng", "sla_ms": 1200},
    ])
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="Services")
    return buf.getvalue()


def run_audit() -> int:
    print("=== 1. CONFIGURATION & PROVIDERS ===")
    print("LLM Provider:", settings.LLM_PROVIDER, "| Active:", llm_provider.active_provider, "| Model:", llm_provider.active_model)
    print("Embedding Provider:", settings.EMBEDDING_PROVIDER, "| Active:", embedding_provider.active_provider, "| Model:", embedding_provider.active_model_name)

    print("\n=== 2. EXTRACTION & CHUNKING AUDIT (MD, TXT, JSON, CSV, DOCX, XLSX) ===")
    for p in sorted(settings.SAMPLE_DOCS_DIR.iterdir()):
        if p.is_file():
            segs = extract_segments(p.read_bytes(), p.name)
            chunks = chunk_segments(segs, "audit_doc", p.name, p.suffix.lstrip("."), "audit", "2026-11-26T00:00:00Z")
            print(f"  {p.name}: {len(segs)} segments -> {len(chunks)} chunks")
            assert len(chunks) > 0, f"Zero chunks for {p.name}"

    docx_segs = extract_segments(_make_sample_docx(), "finops.docx")
    xlsx_segs = extract_segments(_make_sample_xlsx(), "services.xlsx")
    print(f"  finops.docx (in-memory): {len(docx_segs)} segments, preview={docx_segs[0].text[:80]!r}")
    print(f"  services.xlsx (in-memory): {len(xlsx_segs)} segments, preview={xlsx_segs[0].text[:80]!r}")
    assert "Staging" in docx_segs[0].text and "$4,500/month" in docx_segs[0].text
    assert "Vector Gateway" in xlsx_segs[0].text

    print("\n=== 3. EMBEDDING GENERATION AUDIT ===")
    t0 = time.perf_counter()
    vecs = embedding_provider.embed_texts(["Severity 1 incident SLA is 15 minutes", "Unrelated banana recipe"])
    emb_ms = round((time.perf_counter() - t0) * 1000, 2)
    print(f"  Active Embedding Provider after load: {embedding_provider.active_provider} ({embedding_provider.active_model_name})")
    print(f"  Vector dim: {len(vecs[0])}, latency: {emb_ms}ms")
    assert len(vecs[0]) >= 384

    print("\n=== 4. INGESTION & CHROMADB STORAGE AUDIT ===")
    for p in sorted(settings.SAMPLE_DOCS_DIR.iterdir()):
        if p.is_file():
            col = "security" if "security" in p.name else ("engineering" if "handbook" in p.name or "architecture" in p.name else "general")
            rec = ingest_file(p.read_bytes(), p.name, collection=col)
            print(f"  Ingested {p.name}: status={rec.status}, chunks={rec.chunk_count}, doc_id={rec.document_id}")

    print(f"  Total ChromaDB chunks: {vector_store.total_chunks()}")
    assert vector_store.total_chunks() > 0

    print("\n=== 5. HYBRID RETRIEVAL & RERANKING AUDIT ===")
    hits, ret_ms = hybrid_retriever.retrieve("What is the Severity 1 incident acknowledgment SLA?", top_k=4, use_hybrid=True, use_reranking=True)
    print(f"  Retrieved {len(hits)} hits in {ret_ms}ms:")
    for i, h in enumerate(hits, 1):
        print(f"    [{i}] {h['metadata'].get('filename')} | score={h['score']} | vec={h.get('vector_score')} | bm25={h.get('bm25_score')}")
    assert len(hits) > 0
    assert hits[0]["metadata"].get("filename") == "incedo_engineering_handbook.md"

    print("\n=== 6. CONTEXT CONSTRUCTION, GROQ LLM GENERATION & CITATIONS AUDIT ===")
    resp = rag_pipeline.run(
        ChatRequest(
            query="What is the Severity 1 incident acknowledgment and resolution SLA?",
            session_id="audit-session",
        ),
        username="admin",
        allowed_collections=["*"],
    )
    print(f"  Provider used: {resp.provider_used} | Model used: {resp.model_used}")
    print(f"  Grounded: {resp.grounded} | Insufficient context: {resp.insufficient_context}")
    print(f"  Citations ({len(resp.citations)}): {[c.filename for c in resp.citations]}")
    print(f"  Token usage: {resp.token_usage} | Total latency: {resp.total_latency_ms}ms")
    print(f"  Warnings: {resp.guardrail_warnings}")
    print(f"  Answer:\n{resp.answer}\n")
    assert resp.provider_used == "groq", f"Expected groq, got {resp.provider_used} (warnings={resp.guardrail_warnings})"
    assert resp.grounded is True
    assert len(resp.citations) > 0

    print("\n=== 7. INSUFFICIENT CONTEXT REFUSAL AUDIT ===")
    refusal = rag_pipeline.run(
        ChatRequest(
            query="What is the secret recipe for chocolate croissants in Paris?",
            session_id="audit-session",
        ),
        username="admin",
        allowed_collections=["*"],
    )
    print(f"  Grounded: {refusal.grounded} | Insufficient context: {refusal.insufficient_context}")
    print(f"  Answer: {refusal.answer}")

    print("\n=== 8. LIVE EVALUATION RUN AUDIT ===")
    eval_res = evaluation_runner.run_evaluation(
        EvaluationRunRequest(dataset_name="sample_dataset.json", config_label="Live-Groq-Audit"),
        username="admin",
    )
    print(f"  Passed: {eval_res.passed_cases}/{eval_res.total_cases}")
    print(f"  Avg Faithfulness: {eval_res.avg_faithfulness} | Avg Relevance: {eval_res.avg_answer_relevance} | Precision@K: {eval_res.avg_precision_at_k} | MRR: {eval_res.avg_mrr}")
    for c in eval_res.cases:
        print(f"    {c.case_id}: passed={c.passed}, faith={c.faithfulness}, rel={c.answer_relevance}, mrr={c.mrr}, reason={c.failure_reason}")

    print("\nAUDIT COMPLETE.")
    return 0


if __name__ == "__main__":
    sys.exit(run_audit())
