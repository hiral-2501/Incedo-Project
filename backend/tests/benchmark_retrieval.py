"""Systematic RAG Retrieval Quality Benchmark Harness.

Analyzes:
1. Chunk Size & Overlap (400/80, 600/120, 800/150, 1200/200)
2. Retrieval Strategy (Dense-only, BM25-only, Hybrid RRF, Hybrid + Enhanced Reranking)
3. Top-K (K=2, K=3, K=5, K=8)
4. Metadata Collection Filtering (Unfiltered vs Target Collection Filtered)
5. Embedding Models (SentenceTransformers all-MiniLM-L6-v2 vs Local Hash)

Computes Precision@K, Recall@K, MRR, Context Precision, and Latency on the 12-query benchmark dataset.
"""

import io
import json
import re
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np
from rank_bm25 import BM25Okapi

from app.core.config import settings
from app.embeddings.provider import embedding_provider
from app.evaluation.metrics import (
    compute_context_precision,
    compute_mrr,
    compute_precision_at_k,
    compute_recall_at_k,
)
from app.ingestion.chunker import chunk_segments
from app.ingestion.extractors import extract_segments


def _tokenize(text: str) -> List[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


@dataclass
class IndexedChunk:
    chunk_id: str
    filename: str
    collection: str
    text: str
    vector: List[float]


class TransientCorpus:
    """Builds an in-memory vector + BM25 index for parameterized chunking & embedding evaluation."""

    def __init__(self, chunk_size: int, chunk_overlap: int, use_st_embeddings: bool = True):
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.use_st = use_st_embeddings
        self.chunks: List[IndexedChunk] = []
        self._build_index()

    def _build_index(self):
        docs_dir = settings.SAMPLE_DOCS_DIR
        for p in sorted(docs_dir.iterdir()):
            if not p.is_file():
                continue
            col = "security" if "security" in p.name else (
                "engineering" if "handbook" in p.name or "architecture" in p.name else "general"
            )
            segs = extract_segments(p.read_bytes(), p.name)
            c_list = chunk_segments(
                segments=segs,
                document_id=f"doc_{p.stem}",
                filename=p.name,
                file_type=p.suffix.lstrip("."),
                collection=col,
                upload_timestamp="2026-11-26T00:00:00Z",
                chunk_size=self.chunk_size,
                chunk_overlap=self.chunk_overlap,
            )
            texts = [c.text for c in c_list]
            if self.use_st:
                vecs = embedding_provider.embed_texts(texts)
            else:
                vecs = embedding_provider._local_hash_embed(texts)

            for idx, c in enumerate(c_list):
                self.chunks.append(
                    IndexedChunk(
                        chunk_id=c.chunk_id,
                        filename=p.name,
                        collection=col,
                        text=c.text,
                        vector=vecs[idx],
                    )
                )

    def retrieve(
        self,
        query: str,
        top_k: int = 5,
        mode: str = "hybrid_rerank",  # "dense", "bm25", "hybrid", "hybrid_rerank"
        collection: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        target_chunks = self.chunks
        if collection and collection != "all":
            target_chunks = [c for c in self.chunks if c.collection == collection]
            if not target_chunks:  # fallback if filtered out completely
                target_chunks = self.chunks

        if not target_chunks:
            return []

        # 1. Dense Scoring
        if self.use_st:
            q_vec = np.array(embedding_provider.embed_query(query), dtype=np.float32)
        else:
            q_vec = np.array(embedding_provider._local_hash_embed([query])[0], dtype=np.float32)
        q_norm = np.linalg.norm(q_vec) or 1.0

        dense_scores = []
        for idx, ch in enumerate(target_chunks):
            v = np.array(ch.vector, dtype=np.float32)
            v_norm = np.linalg.norm(v) or 1.0
            cos = float(np.dot(q_vec, v) / (q_norm * v_norm))
            dense_scores.append((idx, cos))

        dense_ranked = sorted(dense_scores, key=lambda x: x[1], reverse=True)
        dense_rank_map = {idx: rank for rank, (idx, _) in enumerate(dense_ranked, start=1)}

        # 2. BM25 Scoring
        tokenized_corpus = [_tokenize(c.text) for c in target_chunks]
        q_tokens = _tokenize(query)
        bm25 = BM25Okapi(tokenized_corpus)
        raw_bm25_scores = bm25.get_scores(q_tokens)
        max_bm25 = max(raw_bm25_scores) if len(raw_bm25_scores) > 0 and max(raw_bm25_scores) > 0 else 1.0

        bm25_ranked = sorted(enumerate(raw_bm25_scores), key=lambda x: x[1], reverse=True)
        bm25_rank_map = {idx: rank for rank, (idx, score) in enumerate(bm25_ranked, start=1) if score > 0}

        # 3. Mode Resolution
        candidates = []
        rrf_k = 60.0

        for idx, ch in enumerate(target_chunks):
            v_rank = dense_rank_map.get(idx)
            b_rank = bm25_rank_map.get(idx)
            v_score = dense_scores[idx][1]
            b_score = raw_bm25_scores[idx] / max_bm25 if max_bm25 > 0 else 0.0

            if mode == "dense":
                final_score = v_score
            elif mode == "bm25":
                final_score = b_score
            else:  # hybrid or hybrid_rerank
                rrf_score = 0.0
                if v_rank is not None:
                    rrf_score += 1.0 / (rrf_k + v_rank)
                if b_rank is not None:
                    rrf_score += 1.0 / (rrf_k + b_rank)
                direct_blend = 0.65 * v_score + 0.35 * b_score
                final_score = 0.7 * direct_blend + 0.3 * min(1.0, rrf_score * 30.0)

            candidates.append({
                "chunk_id": ch.chunk_id,
                "filename": ch.filename,
                "collection": ch.collection,
                "text": ch.text,
                "score": final_score,
                "dense_score": v_score,
                "bm25_score": b_score,
            })

        ranked = sorted(candidates, key=lambda x: x["score"], reverse=True)

        # 4. Enhanced Reranker (Lexical overlap + N-gram phrase proximity + Header matching + Numeric match)
        if mode == "hybrid_rerank":
            q_set = set(q_tokens)
            q_lower = query.lower().strip()
            # Extract numbers from query like "85", "15", "180", "25", "95.1"
            q_numbers = re.findall(r"\b\d+(?:\.\d+)?%?\b", q_lower)

            for item in ranked:
                t_lower = item["text"].lower()
                t_set = set(_tokenize(t_lower))
                coverage = len(q_set & t_set) / max(1, len(q_set))

                # Exact sub-phrase bonus
                phrase_bonus = 0.15 if len(q_lower) > 8 and q_lower in t_lower else 0.0

                # Numeric match bonus
                num_bonus = 0.0
                if q_numbers:
                    matched_nums = sum(1 for n in q_numbers if n in t_lower)
                    num_bonus = 0.12 * (matched_nums / len(q_numbers))

                # Section Header bonus (e.g. ## 3. Service Level Objectives)
                header_bonus = 0.08 if any(line.startswith("#") and any(qt in line.lower() for qt in q_set) for line in item["text"].split("\n")) else 0.0

                reranked = 0.55 * item["score"] + 0.25 * coverage + phrase_bonus + num_bonus + header_bonus
                item["score"] = round(min(1.0, reranked), 4)

            ranked = sorted(ranked, key=lambda x: x["score"], reverse=True)

        return ranked[:top_k]


def run_benchmark():
    dataset_path = settings.EVALUATION_DIR / "sample_dataset.json"
    dataset = json.loads(dataset_path.read_text(encoding="utf-8"))
    print(f"Loaded {len(dataset)} representative evaluation benchmark cases.")

    # Matrix of configurations to test
    configs = [
        # Baseline
        {"name": "Chunk 800/150 | Hybrid+Rerank | Top-5 | Unfiltered | SentenceTransformers", "chunk_size": 800, "chunk_overlap": 150, "mode": "hybrid_rerank", "top_k": 5, "use_st": True, "filter_meta": False},
        # Chunking exploration
        {"name": "Chunk 400/80  | Hybrid+Rerank | Top-5 | Unfiltered | SentenceTransformers", "chunk_size": 400, "chunk_overlap": 80,  "mode": "hybrid_rerank", "top_k": 5, "use_st": True, "filter_meta": False},
        {"name": "Chunk 600/120 | Hybrid+Rerank | Top-5 | Unfiltered | SentenceTransformers", "chunk_size": 600, "chunk_overlap": 120, "mode": "hybrid_rerank", "top_k": 5, "use_st": True, "filter_meta": False},
        {"name": "Chunk 1200/200| Hybrid+Rerank | Top-5 | Unfiltered | SentenceTransformers", "chunk_size": 1200, "chunk_overlap": 200, "mode": "hybrid_rerank", "top_k": 5, "use_st": True, "filter_meta": False},
        # Strategy exploration (on best chunk size 600/120)
        {"name": "Chunk 600/120 | Dense Only    | Top-5 | Unfiltered | SentenceTransformers", "chunk_size": 600, "chunk_overlap": 120, "mode": "dense",         "top_k": 5, "use_st": True, "filter_meta": False},
        {"name": "Chunk 600/120 | BM25 Only     | Top-5 | Unfiltered | SentenceTransformers", "chunk_size": 600, "chunk_overlap": 120, "mode": "bm25",          "top_k": 5, "use_st": True, "filter_meta": False},
        {"name": "Chunk 600/120 | Hybrid (No Rerank)| Top-5 | Unfiltered | SentenceTransformers", "chunk_size": 600, "chunk_overlap": 120, "mode": "hybrid",   "top_k": 5, "use_st": True, "filter_meta": False},
        # Top-K exploration
        {"name": "Chunk 600/120 | Hybrid+Rerank | Top-2 | Unfiltered | SentenceTransformers", "chunk_size": 600, "chunk_overlap": 120, "mode": "hybrid_rerank", "top_k": 2, "use_st": True, "filter_meta": False},
        {"name": "Chunk 600/120 | Hybrid+Rerank | Top-3 | Unfiltered | SentenceTransformers", "chunk_size": 600, "chunk_overlap": 120, "mode": "hybrid_rerank", "top_k": 3, "use_st": True, "filter_meta": False},
        {"name": "Chunk 600/120 | Hybrid+Rerank | Top-8 | Unfiltered | SentenceTransformers", "chunk_size": 600, "chunk_overlap": 120, "mode": "hybrid_rerank", "top_k": 8, "use_st": True, "filter_meta": False},
        # Metadata Filtering exploration
        {"name": "Chunk 600/120 | Hybrid+Rerank | Top-5 | Metadata Filtered | SentenceTransformers", "chunk_size": 600, "chunk_overlap": 120, "mode": "hybrid_rerank", "top_k": 5, "use_st": True, "filter_meta": True},
        # Embedding Model exploration
        {"name": "Chunk 600/120 | Hybrid+Rerank | Top-5 | Unfiltered | Local Hashing",        "chunk_size": 600, "chunk_overlap": 120, "mode": "hybrid_rerank", "top_k": 5, "use_st": False, "filter_meta": False},
    ]

    # Prebuild corpora to cache embeddings across same chunk configurations
    corpora: Dict[str, TransientCorpus] = {}
    print("\n--- Prebuilding Indexed Corpora ---")
    for cfg in configs:
        key = f"{cfg['chunk_size']}_{cfg['chunk_overlap']}_{cfg['use_st']}"
        if key not in corpora:
            print(f"Indexing corpus for chunk_size={cfg['chunk_size']}, overlap={cfg['chunk_overlap']}, ST={cfg['use_st']}...")
            corpora[key] = TransientCorpus(cfg["chunk_size"], cfg["chunk_overlap"], cfg["use_st"])

    print("\n=== BENCHMARK EXECUTION ACROSS CONFIGURATIONS ===")
    results_summary = []

    for cfg in configs:
        key = f"{cfg['chunk_size']}_{cfg['chunk_overlap']}_{cfg['use_st']}"
        corpus = corpora[key]

        precisions = []
        recalls = []
        mrrs = []
        ctx_precs = []
        latencies = []

        for item in dataset:
            q = item["question"]
            exp = item["expected_sources"]
            col = item.get("target_collection") if cfg["filter_meta"] else None

            t0 = time.perf_counter()
            hits = corpus.retrieve(query=q, top_k=cfg["top_k"], mode=cfg["mode"], collection=col)
            lat_ms = (time.perf_counter() - t0) * 1000

            retrieved_sources = [h["filename"] for h in hits]
            precisions.append(compute_precision_at_k(retrieved_sources, exp))
            recalls.append(compute_recall_at_k(retrieved_sources, exp))
            mrrs.append(compute_mrr(retrieved_sources, exp))
            ctx_precs.append(compute_context_precision(retrieved_sources, exp))
            latencies.append(lat_ms)

        n = len(dataset)
        avg_p = round(sum(precisions) / n, 4)
        avg_r = round(sum(recalls) / n, 4)
        avg_mrr = round(sum(mrrs) / n, 4)
        avg_cp = round(sum(ctx_precs) / n, 4)
        avg_lat = round(sum(latencies) / n, 2)

        # Composite Retrieval Quality Score: F1-score of Precision & Recall weighted with MRR
        f1 = (2 * avg_p * avg_r) / (avg_p + avg_r) if (avg_p + avg_r) > 0 else 0.0
        composite_score = round(0.40 * f1 + 0.40 * avg_mrr + 0.20 * avg_cp, 4)

        summary = {
            "name": cfg["name"],
            "chunk_size": cfg["chunk_size"],
            "chunk_overlap": cfg["chunk_overlap"],
            "mode": cfg["mode"],
            "top_k": cfg["top_k"],
            "use_st": cfg["use_st"],
            "filter_meta": cfg["filter_meta"],
            "precision_at_k": avg_p,
            "recall_at_k": avg_r,
            "f1": round(f1, 4),
            "mrr": avg_mrr,
            "context_precision": avg_cp,
            "latency_ms": avg_lat,
            "composite_score": composite_score,
        }
        results_summary.append(summary)

    # Print Leaderboard
    results_summary.sort(key=lambda x: x["composite_score"], reverse=True)
    print("\n" + "=" * 120)
    print(f"{'RANK':<5} | {'CONFIGURATION':<62} | {'P@K':<6} | {'R@K':<6} | {'F1':<6} | {'MRR':<6} | {'CTX_P':<6} | {'LAT(ms)':<7} | {'SCORE':<6}")
    print("=" * 120)
    for rank, r in enumerate(results_summary, start=1):
        print(f"#{rank:<4} | {r['name']:<62} | {r['precision_at_k']:<6.3f} | {r['recall_at_k']:<6.3f} | {r['f1']:<6.3f} | {r['mrr']:<6.3f} | {r['context_precision']:<6.3f} | {r['latency_ms']:<7.2f} | {r['composite_score']:<6.3f}")
    print("=" * 120)

    best = results_summary[0]
    print(f"\nWINNING CONFIGURATION: {best['name']}")
    print(f"Metrics: Recall@K={best['recall_at_k']*100:.1f}%, Precision@K={best['precision_at_k']*100:.1f}%, MRR={best['mrr']:.3f}, Latency={best['latency_ms']}ms")

    # Save benchmark report to data/evaluation/
    report_file = settings.EVALUATION_DIR / "retrieval_benchmark_results.json"
    report_file.write_text(json.dumps({"benchmark_timestamp": time.time(), "rankings": results_summary, "best_config": best}, indent=2), encoding="utf-8")
    print(f"Full benchmark results written to: {report_file}")
    return 0


if __name__ == "__main__":
    sys.exit(run_benchmark())
