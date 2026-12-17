"""Hybrid retrieval combining ChromaDB vector similarity, BM25 lexical search, RRF, and reranking."""

import re
import time
from typing import Any, Dict, List, Optional

from rank_bm25 import BM25Okapi

from app.core.config import settings
from app.embeddings.provider import embedding_provider
from app.vectorstore.chroma_store import vector_store


def _tokenize(text: str) -> List[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


class HybridRetriever:
    """Combines dense vector search and BM25 using Reciprocal Rank Fusion (RRF) and optional reranking."""

    def retrieve(
        self,
        query: str,
        top_k: Optional[int] = None,
        collection: Optional[str] = None,
        allowed_collections: Optional[List[str]] = None,
        use_hybrid: Optional[bool] = None,
        use_reranking: Optional[bool] = None,
    ) -> tuple[List[Dict[str, Any]], float]:
        t0 = time.perf_counter()
        k = top_k or settings.DEFAULT_TOP_K
        hybrid_enabled = settings.ENABLE_HYBRID_SEARCH if use_hybrid is None else use_hybrid
        rerank_enabled = settings.ENABLE_RERANKING if use_reranking is None else use_reranking

        candidate_k = min(max(k * 3, 10), 40)
        query_vec = embedding_provider.embed_query(query)
        vector_hits = vector_store.query_vectors(
            query_embedding=query_vec,
            top_k=candidate_k,
            collection=collection,
            allowed_collections=allowed_collections,
        )

        if not vector_hits and not hybrid_enabled:
            return [], round((time.perf_counter() - t0) * 1000, 2)

        # Build candidate map keyed by chunk_id
        candidates: Dict[str, Dict[str, Any]] = {}
        for rank, hit in enumerate(vector_hits, start=1):
            candidates[hit["chunk_id"]] = {
                **hit,
                "vector_rank": rank,
                "bm25_score": 0.0,
                "bm25_rank": None,
            }

        if hybrid_enabled:
            all_chunks = vector_store.get_all_chunks(collection=collection)
            if allowed_collections and "*" not in allowed_collections:
                all_chunks = [
                    c for c in all_chunks
                    if c.get("metadata", {}).get("collection", "default") in allowed_collections
                ]
            if all_chunks:
                tokenized_corpus = [_tokenize(c["text"]) for c in all_chunks]
                query_tokens = _tokenize(query)
                if query_tokens and any(tokenized_corpus):
                    bm25 = BM25Okapi(tokenized_corpus)
                    scores = bm25.get_scores(query_tokens)
                    max_score = max(scores) if len(scores) > 0 and max(scores) > 0 else 1.0
                    scored_indices = sorted(
                        range(len(all_chunks)),
                        key=lambda idx: scores[idx],
                        reverse=True,
                    )[:candidate_k]

                    for rank, idx in enumerate(scored_indices, start=1):
                        raw_bm25 = float(scores[idx])
                        if raw_bm25 <= 0:
                            continue
                        norm_bm25 = round(raw_bm25 / max_score, 4)
                        chunk = all_chunks[idx]
                        cid = chunk["chunk_id"]
                        if cid not in candidates:
                            candidates[cid] = {
                                "chunk_id": cid,
                                "text": chunk["text"],
                                "metadata": chunk.get("metadata", {}),
                                "vector_score": 0.0,
                                "vector_rank": None,
                                "bm25_score": norm_bm25,
                                "bm25_rank": rank,
                            }
                        else:
                            candidates[cid]["bm25_score"] = norm_bm25
                            candidates[cid]["bm25_rank"] = rank

        # Reciprocal Rank Fusion (RRF)
        rrf_k = 60.0
        for item in candidates.values():
            v_score = float(item.get("vector_score", 0.0))
            b_score = float(item.get("bm25_score", 0.0))
            rrf_score = 0.0
            if item["vector_rank"] is not None and v_score > 0.05:
                rrf_score += 1.0 / (rrf_k + item["vector_rank"])
            if item["bm25_rank"] is not None and b_score > 0.0:
                rrf_score += 1.0 / (rrf_k + item["bm25_rank"])
            # Blend RRF with direct similarity signals; avoid inflating zero-match chunks
            direct_blend = 0.65 * v_score + 0.35 * b_score
            rrf_component = 0.3 * min(1.0, rrf_score * 30.0) if direct_blend > 0.08 else 0.0
            item["rrf_score"] = rrf_score
            item["score"] = round(min(1.0, 0.7 * direct_blend + rrf_component), 4)

        ranked = sorted(candidates.values(), key=lambda x: (x["rrf_score"], x["score"]), reverse=True)

        if rerank_enabled and ranked:
            ranked = self._rerank(query, ranked)

        latency_ms = round((time.perf_counter() - t0) * 1000, 2)
        return ranked[:k], latency_ms

    def _rerank(self, query: str, items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Enhanced multi-signal reranker: token coverage, exact phrase proximity, numeric token matches, and section headers."""
        q_tokens = _tokenize(query)
        q_set = set(q_tokens)
        q_lower = query.lower().strip()
        q_numbers = re.findall(r"\b\d+(?:\.\d+)?%?\b", q_lower)

        for item in items:
            t_lower = item["text"].lower()
            t_set = set(_tokenize(t_lower))
            coverage = len(q_set & t_set) / max(1, len(q_set))

            # Exact sub-phrase bonus
            phrase_bonus = 0.15 if len(q_lower) > 8 and q_lower in t_lower else 0.0

            # Numeric token match bonus (critical for SLAs, SLOs, metrics, and percentages)
            num_bonus = 0.0
            if q_numbers:
                matched_nums = sum(1 for n in q_numbers if n in t_lower)
                num_bonus = 0.12 * (matched_nums / len(q_numbers))

            # Section Header match bonus (e.g., Markdown ## headers matching query keywords)
            header_bonus = 0.08 if any(
                line.startswith("#") and any(qt in line.lower() for qt in q_set)
                for line in item["text"].split("\n")
            ) else 0.0

            rerank_score = 0.55 * item["score"] + 0.25 * coverage + phrase_bonus + num_bonus + header_bonus
            item["score"] = round(min(1.0, rerank_score), 4)

        return sorted(items, key=lambda x: x["score"], reverse=True)


hybrid_retriever = HybridRetriever()
