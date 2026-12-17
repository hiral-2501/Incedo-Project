"""End-to-end RAG execution pipeline with guardrails, citations, and chat history."""

import threading
import time
import uuid
from datetime import datetime, timezone
from typing import Dict, List, Optional

from app.core.config import settings
from app.core.logging_config import logger
from app.guardrails.engine import guardrails_engine
from app.monitoring.tracker import monitoring_tracker
from app.rag.llm_provider import llm_provider
from app.rag.prompts import prompt_manager
from app.retrieval.hybrid import hybrid_retriever
from app.schemas.chat import ChatMessageRecord, ChatRequest, ChatResponse, SourceCitation


class RAGPipeline:
    """Orchestrates secure, grounded Retrieval-Augmented Generation."""

    MIN_RELEVANCE_THRESHOLD = 0.15

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._sessions: Dict[str, List[ChatMessageRecord]] = {}

    def _suggest_follow_ups(self, query: str, citations: List[SourceCitation]) -> List[str]:
        if not citations:
            return [
                "Which documents are currently indexed in the knowledge repository?",
                "What topics are covered in the uploaded company policies?",
            ]
        top_file = citations[0].filename
        return [
            f"Can you summarize the key requirements mentioned in {top_file}?",
            f"Are there any compliance or security exceptions related to '{query[:40]}'?",
            "What metrics or SLA targets apply to this topic?",
        ]

    def run(
        self,
        req: ChatRequest,
        username: str = "system",
        allowed_collections: Optional[List[str]] = None,
    ) -> ChatResponse:
        t_start = time.perf_counter()
        query_id = f"q_{uuid.uuid4().hex[:12]}"
        now_iso = datetime.now(timezone.utc).isoformat()

        # 1. Input Guardrails
        guard_in = guardrails_engine.check_input(req.query, user=username)
        if not guard_in.allowed:
            total_ms = round((time.perf_counter() - t_start) * 1000, 2)
            monitoring_tracker.record_query(
                query_id=query_id,
                query_preview=req.query[:120],
                latency_ms=total_ms,
                retrieval_latency_ms=0.0,
                tokens_used=0,
                success=False,
                guardrail_blocked=True,
                error_type="guardrail_block",
            )
            return ChatResponse(
                query_id=query_id,
                session_id=req.session_id,
                query=req.query,
                answer=guard_in.reason,
                grounded=False,
                insufficient_context=True,
                citations=[],
                follow_up_questions=[],
                guardrail_status="blocked",
                guardrail_warnings=guard_in.warnings,
                prompt_version=prompt_manager.get_active().version_id,
                constructed_prompt_preview="[Blocked before prompt construction]",
                model_used="guardrails",
                provider_used="guardrails",
                retrieval_latency_ms=0.0,
                generation_latency_ms=0.0,
                total_latency_ms=total_ms,
                token_usage={"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
                timestamp=now_iso,
            )

        # 2. Prompt Template Selection
        template = (
            prompt_manager.get_by_id(req.prompt_version)
            if req.prompt_version
            else prompt_manager.get_active()
        ) or prompt_manager.get_active()

        top_k = req.top_k or template.top_k or settings.DEFAULT_TOP_K
        temperature = req.temperature if req.temperature is not None else template.temperature

        # 3. Hybrid Retrieval
        retrieved, retrieval_ms = hybrid_retriever.retrieve(
            query=guard_in.sanitized_text,
            top_k=top_k,
            collection=req.collection,
            allowed_collections=allowed_collections,
            use_hybrid=req.use_hybrid,
            use_reranking=req.use_reranking,
        )

        # Filter out ultra-low relevance noise
        relevant_chunks = [c for c in retrieved if c.get("score", 0.0) >= self.MIN_RELEVANCE_THRESHOLD]

        # 4. Context Isolation & Sanitization
        warnings: List[str] = list(guard_in.warnings)
        sanitized_chunks: List[dict] = []
        for c in relevant_chunks:
            clean_text, chunk_warns = guardrails_engine.sanitize_retrieved_chunk(c["text"])
            warnings.extend(chunk_warns)
            sanitized_chunks.append({**c, "text": clean_text})

        citations: List[SourceCitation] = []
        for c in sanitized_chunks:
            meta = c.get("metadata", {})
            excerpt = c["text"][:260] + ("..." if len(c["text"]) > 260 else "")
            citations.append(
                SourceCitation(
                    chunk_id=c["chunk_id"],
                    document_id=str(meta.get("document_id", "unknown")),
                    filename=str(meta.get("filename", "unknown")),
                    collection=str(meta.get("collection", "default")),
                    page_number=meta.get("page_number"),
                    excerpt=excerpt,
                    full_text=c["text"],
                    relevance_score=float(c.get("score", 0.0)),
                    vector_score=c.get("vector_score"),
                    bm25_score=c.get("bm25_score"),
                )
            )

        # 5. Insufficient Context Guard
        if not sanitized_chunks:
            answer = (
                "I cannot find sufficient supporting information in the uploaded knowledge base "
                "to answer this question. Please upload relevant documents or select a different collection."
            )
            total_ms = round((time.perf_counter() - t_start) * 1000, 2)
            self._append_history(
                session_id=req.session_id,
                user_query=req.query,
                answer=answer,
                citations=[],
                follow_ups=self._suggest_follow_ups(req.query, []),
                grounded=False,
                guardrail_status="passed",
                model_used="insufficient-context-guard",
                latency_ms=total_ms,
                timestamp=now_iso,
            )
            monitoring_tracker.record_query(
                query_id=query_id,
                query_preview=req.query[:120],
                latency_ms=total_ms,
                retrieval_latency_ms=retrieval_ms,
                tokens_used=0,
                success=True,
            )
            return ChatResponse(
                query_id=query_id,
                session_id=req.session_id,
                query=req.query,
                answer=answer,
                grounded=False,
                insufficient_context=True,
                citations=[],
                follow_up_questions=self._suggest_follow_ups(req.query, []),
                guardrail_status="passed",
                guardrail_warnings=warnings,
                prompt_version=template.version_id,
                constructed_prompt_preview="[No relevant chunks retrieved above threshold]",
                model_used=llm_provider.active_model,
                provider_used=llm_provider.active_provider,
                retrieval_latency_ms=retrieval_ms,
                generation_latency_ms=0.0,
                total_latency_ms=total_ms,
                token_usage={"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
                timestamp=now_iso,
            )

        # 6. Construct Context-Aware Prompt
        context_block = prompt_manager.build_context_block(
            sanitized_chunks, max_tokens=template.max_context_tokens
        )
        user_prompt = template.user_prompt_template.format(
            context=context_block,
            question=guard_in.sanitized_text,
        )
        constructed_preview = f"=== SYSTEM PROMPT ===\n{template.system_prompt}\n\n=== USER PROMPT ===\n{user_prompt}"

        # 7. LLM Generation
        gen_result = llm_provider.generate(
            system_prompt=template.system_prompt,
            user_prompt=user_prompt,
            temperature=temperature,
            retrieved_chunks=sanitized_chunks,
        )
        if gen_result.error:
            warnings.append(gen_result.error)
            monitoring_tracker.record_llm_error()

        # 8. Output Guardrails
        guard_out = guardrails_engine.validate_output(
            gen_result.text, has_context=True, user=username
        )
        warnings.extend(guard_out.warnings)
        final_answer = guard_out.sanitized_text
        insufficient = "cannot find sufficient supporting information" in final_answer.lower()

        total_ms = round((time.perf_counter() - t_start) * 1000, 2)
        follow_ups = self._suggest_follow_ups(req.query, citations)

        self._append_history(
            session_id=req.session_id,
            user_query=req.query,
            answer=final_answer,
            citations=citations,
            follow_ups=follow_ups,
            grounded=guard_out.allowed and not insufficient,
            guardrail_status=guard_out.status,
            model_used=gen_result.model,
            latency_ms=total_ms,
            timestamp=now_iso,
        )

        monitoring_tracker.record_query(
            query_id=query_id,
            query_preview=req.query[:120],
            latency_ms=total_ms,
            retrieval_latency_ms=retrieval_ms,
            tokens_used=gen_result.token_usage.get("total_tokens", 0),
            success=guard_out.allowed,
            guardrail_blocked=not guard_out.allowed,
        )

        logger.info(
            f"RAG query completed in {total_ms}ms",
            extra={
                "event": "rag_query",
                "metadata": {
                    "query_id": query_id,
                    "provider": gen_result.provider,
                    "citations": len(citations),
                    "latency_ms": total_ms,
                },
            },
        )

        return ChatResponse(
            query_id=query_id,
            session_id=req.session_id,
            query=req.query,
            answer=final_answer,
            grounded=guard_out.allowed and not insufficient,
            insufficient_context=insufficient,
            citations=citations,
            follow_up_questions=follow_ups,
            guardrail_status=guard_out.status,
            guardrail_warnings=list(dict.fromkeys(warnings)),
            prompt_version=template.version_id,
            constructed_prompt_preview=constructed_preview,
            model_used=gen_result.model,
            provider_used=gen_result.provider,
            retrieval_latency_ms=retrieval_ms,
            generation_latency_ms=gen_result.latency_ms,
            total_latency_ms=total_ms,
            token_usage=gen_result.token_usage,
            timestamp=now_iso,
        )

    def _append_history(
        self,
        session_id: str,
        user_query: str,
        answer: str,
        citations: List[SourceCitation],
        follow_ups: List[str],
        grounded: bool,
        guardrail_status: str,
        model_used: str,
        latency_ms: float,
        timestamp: str,
    ) -> None:
        with self._lock:
            history = self._sessions.setdefault(session_id, [])
            history.append(
                ChatMessageRecord(
                    id=f"msg_{uuid.uuid4().hex[:10]}",
                    session_id=session_id,
                    role="user",
                    content=user_query,
                    timestamp=timestamp,
                )
            )
            history.append(
                ChatMessageRecord(
                    id=f"msg_{uuid.uuid4().hex[:10]}",
                    session_id=session_id,
                    role="assistant",
                    content=answer,
                    citations=citations,
                    follow_up_questions=follow_ups,
                    grounded=grounded,
                    guardrail_status=guardrail_status,
                    model_used=model_used,
                    latency_ms=latency_ms,
                    timestamp=timestamp,
                )
            )

    def get_history(self, session_id: str = "default-session") -> List[ChatMessageRecord]:
        with self._lock:
            return list(self._sessions.get(session_id, []))

    def clear_history(self, session_id: str = "default-session") -> None:
        with self._lock:
            self._sessions.pop(session_id, None)


rag_pipeline = RAGPipeline()
