"""Configurable embedding provider with local fallback so the app runs offline/without paid keys."""

import hashlib
import math
import re
from typing import List

import httpx
import numpy as np

from app.core.config import settings
from app.core.logging_config import logger


class EmbeddingProvider:
    """Generates dense vector embeddings using SentenceTransformers, OpenAI, or deterministic local hashing."""

    def __init__(self) -> None:
        self._st_model = None
        self._st_model_name: str = ""
        self._fallback_dim: int = 384

    @property
    def active_provider(self) -> str:
        if settings.EMBEDDING_PROVIDER == "openai" and settings.OPENAI_API_KEY:
            return "openai"
        if settings.EMBEDDING_PROVIDER == "sentence_transformers":
            return "sentence_transformers"
        return "local_tfidf"

    @property
    def active_model_name(self) -> str:
        if self.active_provider == "openai":
            return settings.OPENAI_EMBEDDING_MODEL
        if self.active_provider == "sentence_transformers":
            return settings.EMBEDDING_MODEL
        return "deterministic-ngram-hash-384d"

    def _load_sentence_transformer(self):
        if self._st_model is None or self._st_model_name != settings.EMBEDDING_MODEL:
            try:
                from sentence_transformers import SentenceTransformer

                logger.info(
                    f"Loading SentenceTransformer model: {settings.EMBEDDING_MODEL}",
                    extra={"event": "embedding_model_load"},
                )
                self._st_model = SentenceTransformer(settings.EMBEDDING_MODEL)
                self._st_model_name = settings.EMBEDDING_MODEL
            except Exception as exc:
                logger.warning(
                    f"SentenceTransformer load failed ({exc}); using deterministic local fallback.",
                    extra={"event": "embedding_fallback"},
                )
                self._st_model = None
        return self._st_model

    def _local_hash_embed(self, texts: List[str]) -> List[List[float]]:
        """Deterministic 384-d unit-normalized feature-hashing embeddings (word + char-trigram)."""
        vectors: List[List[float]] = []
        dim = self._fallback_dim
        for text in texts:
            vec = np.zeros(dim, dtype=np.float32)
            tokens = re.findall(r"[a-z0-9]+", text.lower())
            features = list(tokens)
            for tok in tokens:
                if len(tok) >= 3:
                    for i in range(len(tok) - 2):
                        features.append(tok[i : i + 3])
            for feat in features:
                digest = hashlib.sha256(feat.encode("utf-8")).digest()
                idx = int.from_bytes(digest[:4], "little") % dim
                sign = 1.0 if (digest[4] & 1) == 0 else -1.0
                vec[idx] += sign
            norm = float(np.linalg.norm(vec))
            if norm > 0:
                vec = vec / norm
            vectors.append(vec.tolist())
        return vectors

    def _openai_embed(self, texts: List[str]) -> List[List[float]]:
        headers = {
            "Authorization": f"Bearer {settings.OPENAI_API_KEY}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": settings.OPENAI_EMBEDDING_MODEL,
            "input": texts,
        }
        with httpx.Client(timeout=30.0) as client:
            resp = client.post("https://api.openai.com/v1/embeddings", headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()
        return [item["embedding"] for item in sorted(data["data"], key=lambda x: x["index"])]

    def embed_texts(self, texts: List[str]) -> List[List[float]]:
        if not texts:
            return []
        provider = self.active_provider
        if provider == "openai":
            try:
                return self._openai_embed(texts)
            except Exception as exc:
                logger.warning(f"OpenAI embedding failed ({exc}); falling back to local embeddings.")
        if provider == "sentence_transformers":
            model = self._load_sentence_transformer()
            if model is not None:
                arr = model.encode(texts, normalize_embeddings=True, show_progress_bar=False)
                return [row.tolist() for row in arr]
        return self._local_hash_embed(texts)

    def embed_query(self, query: str) -> List[float]:
        return self.embed_texts([query])[0]


embedding_provider = EmbeddingProvider()
