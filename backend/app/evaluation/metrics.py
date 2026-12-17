"""Transparent RAGAS-aligned and IR evaluation metrics."""

import re
from typing import List

import numpy as np

from app.embeddings.provider import embedding_provider


_STOPWORDS = {
    "a", "an", "the", "is", "are", "was", "were", "be", "been", "being",
    "in", "on", "at", "to", "for", "of", "with", "by", "from", "and", "or",
    "that", "this", "it", "as", "can", "will", "should", "has", "have", "had",
    "which", "who", "whom", "whose", "when", "where", "why", "how", "all",
    "any", "both", "each", "few", "more", "most", "other", "some", "such",
    "no", "nor", "not", "only", "own", "same", "so", "than", "too", "very",
    # Procedural markdown & discourse formatting tokens
    "component", "components", "requirement", "requirements", "target", "targets",
    "table", "column", "summary", "details", "information", "specified", "specifies",
    "reported", "resolve", "completed", "included", "completeness", "following",
    "note", "notes", "source", "sources", "section", "document", "provides", "additional",
    "specifications", "specification", "defined", "definition", "stated", "mentioned",
}


def _content_tokens(text: str) -> set[str]:
    tokens = re.findall(r"[a-z0-9]+", text.lower())
    return {t for t in tokens if len(t) > 2 and t not in _STOPWORDS}


def _cosine_sim(a: List[float], b: List[float]) -> float:
    va = np.array(a, dtype=np.float32)
    vb = np.array(b, dtype=np.float32)
    denom = float(np.linalg.norm(va) * np.linalg.norm(vb))
    if denom == 0.0:
        return 0.0
    return float(max(0.0, min(1.0, np.dot(va, vb) / denom)))


def compute_faithfulness(answer: str, context_chunks: List[str]) -> float:
    """
    Measure what fraction of answer factual claims are grounded in the retrieved context.
    Evaluates lexical entity overlap (excluding discourse markers) and best-chunk semantic alignment.
    Returns a score in [0, 1].
    """
    if not answer.strip() or not context_chunks:
        return 0.0
    if "cannot find sufficient supporting information" in answer.lower():
        return 1.0  # Honest refusal is faithful to missing context

    clean_answer = re.sub(r"[\[【]source\s*\d+[\]】]", "", answer, flags=re.IGNORECASE).strip()
    ans_tokens = _content_tokens(clean_answer)
    if not ans_tokens:
        return 1.0

    ctx_tokens = set()
    for ch in context_chunks:
        ctx_tokens |= {t for t in re.findall(r"[a-z0-9]+", ch.lower()) if len(t) > 2}

    lexical_grounding = len(ans_tokens & ctx_tokens) / len(ans_tokens)

    # Calculate maximum chunk-level semantic alignment rather than a diluted concatenated blob
    ans_vec = embedding_provider.embed_texts([clean_answer])[0]
    chunk_vecs = embedding_provider.embed_texts(context_chunks)
    max_chunk_sim = max((_cosine_sim(ans_vec, cv) for cv in chunk_vecs), default=lexical_grounding)

    return round(min(1.0, 0.40 * lexical_grounding + 0.60 * max_chunk_sim), 4)


def compute_answer_relevance(question: str, answer: str, expected_answer: str) -> float:
    """Measure semantic + lexical alignment between generated answer, question, and expected answer."""
    if not answer.strip():
        return 0.0
    vecs = embedding_provider.embed_texts([question, answer, expected_answer])
    q_sim = _cosine_sim(vecs[0], vecs[1])
    exp_sim = _cosine_sim(vecs[1], vecs[2])

    exp_tokens = _content_tokens(expected_answer)
    ans_tokens = _content_tokens(answer)
    token_f1 = 0.0
    if exp_tokens and ans_tokens:
        overlap = len(exp_tokens & ans_tokens)
        prec = overlap / len(ans_tokens)
        rec = overlap / len(exp_tokens)
        if prec + rec > 0:
            token_f1 = 2 * prec * rec / (prec + rec)

    return round(min(1.0, 0.30 * q_sim + 0.45 * exp_sim + 0.25 * token_f1), 4)


def compute_precision_at_k(retrieved_sources: List[str], expected_sources: List[str]) -> float:
    """Fraction of retrieved documents that match expected relevant source filenames."""
    if not retrieved_sources:
        return 0.0
    expected_set = {s.lower() for s in expected_sources}
    hits = sum(1 for src in retrieved_sources if src.lower() in expected_set)
    return round(hits / len(retrieved_sources), 4)


def compute_recall_at_k(retrieved_sources: List[str], expected_sources: List[str]) -> float:
    """Fraction of expected relevant documents that were retrieved in top-k."""
    if not expected_sources:
        return 1.0
    retrieved_set = {s.lower() for s in retrieved_sources}
    hits = sum(1 for src in expected_sources if src.lower() in retrieved_set)
    return round(hits / len(expected_sources), 4)


def compute_mrr(retrieved_sources: List[str], expected_sources: List[str]) -> float:
    """Mean Reciprocal Rank of the first relevant retrieved source."""
    expected_set = {s.lower() for s in expected_sources}
    for rank, src in enumerate(retrieved_sources, start=1):
        if src.lower() in expected_set:
            return round(1.0 / rank, 4)
    return 0.0


def compute_context_precision(retrieved_sources: List[str], expected_sources: List[str]) -> float:
    """Weighted precision rewarding relevant chunks appearing earlier in the ranked list."""
    if not retrieved_sources or not expected_sources:
        return 0.0
    expected_set = {s.lower() for s in expected_sources}
    precisions = []
    relevant_so_far = 0
    for idx, src in enumerate(retrieved_sources, start=1):
        if src.lower() in expected_set:
            relevant_so_far += 1
            precisions.append(relevant_so_far / idx)
    if not precisions:
        return 0.0
    return round(sum(precisions) / len(precisions), 4)


def compute_context_recall(expected_answer: str, context_chunks: List[str]) -> float:
    """Fraction of expected answer key concepts present in the retrieved context."""
    exp_tokens = _content_tokens(expected_answer)
    if not exp_tokens:
        return 1.0
    if not context_chunks:
        return 0.0
    ctx_tokens = set()
    for ch in context_chunks:
        ctx_tokens |= _content_tokens(ch)
    return round(len(exp_tokens & ctx_tokens) / len(exp_tokens), 4)
