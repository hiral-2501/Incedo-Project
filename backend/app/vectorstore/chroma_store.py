"""Persistent ChromaDB vector store paired with a JSON-backed document metadata registry."""

import json
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional

import chromadb

from app.core.config import settings
from app.core.logging_config import logger
from app.ingestion.chunker import DocumentChunk
from app.schemas.documents import DocumentRecord


class VectorStoreManager:
    """Manages persistent ChromaDB collections and document metadata."""

    COLLECTION_NAME = "incedo_knowledge_base"

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._client = chromadb.PersistentClient(path=str(settings.CHROMA_DIR))
        self._collection = self._client.get_or_create_collection(
            name=self.COLLECTION_NAME,
            metadata={"hnsw:space": "cosine"},
        )
        self._registry_path: Path = settings.PROCESSED_DIR / "document_registry.json"
        self._registry: Dict[str, DocumentRecord] = self._load_registry()

    def _load_registry(self) -> Dict[str, DocumentRecord]:
        if not self._registry_path.exists():
            return {}
        try:
            raw = json.loads(self._registry_path.read_text(encoding="utf-8"))
            return {doc_id: DocumentRecord(**item) for doc_id, item in raw.items()}
        except Exception as exc:
            logger.warning(f"Failed to load document registry: {exc}")
            return {}

    def _save_registry(self) -> None:
        payload = {doc_id: rec.model_dump() for doc_id, rec in self._registry.items()}
        self._registry_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def has_content_hash(self, content_hash: str, collection: str) -> Optional[DocumentRecord]:
        with self._lock:
            for rec in self._registry.values():
                if rec.content_hash == content_hash and rec.collection == collection and rec.status == "indexed":
                    return rec
            return None

    def add_document(
        self,
        record: DocumentRecord,
        chunks: List[DocumentChunk],
        embeddings: List[List[float]],
    ) -> None:
        with self._lock:
            if chunks:
                self._collection.upsert(
                    ids=[c.chunk_id for c in chunks],
                    documents=[c.text for c in chunks],
                    embeddings=embeddings,
                    metadatas=[c.metadata for c in chunks],
                )
            self._registry[record.document_id] = record
            self._save_registry()

    def list_documents(
        self,
        file_type: Optional[str] = None,
        collection: Optional[str] = None,
        date_from: Optional[str] = None,
    ) -> List[DocumentRecord]:
        with self._lock:
            docs = list(self._registry.values())
        if file_type:
            ft = file_type.lower().lstrip(".")
            docs = [d for d in docs if d.file_type.lower().lstrip(".") == ft]
        if collection and collection != "all":
            docs = [d for d in docs if d.collection == collection]
        if date_from:
            docs = [d for d in docs if d.upload_timestamp[:10] >= date_from]
        docs.sort(key=lambda d: d.upload_timestamp, reverse=True)
        return docs

    def get_document(self, document_id: str) -> Optional[DocumentRecord]:
        with self._lock:
            return self._registry.get(document_id)

    def delete_document(self, document_id: str) -> bool:
        with self._lock:
            rec = self._registry.get(document_id)
            if rec is None:
                return False
            try:
                self._collection.delete(where={"document_id": document_id})
            except Exception as exc:
                logger.warning(f"Chroma delete warning for {document_id}: {exc}")
            stored_path = rec.metadata.get("stored_path") if rec.metadata else None
            if stored_path:
                raw_file = settings.UPLOADS_DIR / Path(str(stored_path)).name
                if raw_file.exists():
                    try:
                        raw_file.unlink()
                    except OSError as exc:
                        logger.warning(f"Could not remove uploaded file {raw_file.name}: {exc}")
            del self._registry[document_id]
            self._save_registry()
            return True

    def get_all_chunks(self, collection: Optional[str] = None) -> List[Dict[str, Any]]:
        """Return all stored chunks and metadata for BM25 indexing and inspection."""
        with self._lock:
            where_filter = {"collection": collection} if (collection and collection != "all") else None
            data = self._collection.get(
                where=where_filter,
                include=["documents", "metadatas"],
            )
        ids = data.get("ids") or []
        docs = data.get("documents") or []
        metas = data.get("metadatas") or []
        results: List[Dict[str, Any]] = []
        for idx, chunk_id in enumerate(ids):
            results.append(
                {
                    "chunk_id": chunk_id,
                    "text": docs[idx] if idx < len(docs) else "",
                    "metadata": metas[idx] if idx < len(metas) else {},
                }
            )
        return results

    def query_vectors(
        self,
        query_embedding: List[float],
        top_k: int = 5,
        collection: Optional[str] = None,
        allowed_collections: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        with self._lock:
            total_count = self._collection.count()
            if total_count == 0:
                return []

            where_filter: Optional[Dict[str, Any]] = None
            effective_collections: Optional[List[str]] = None

            # Strictly enforce RBAC allowed_collections boundary
            if allowed_collections and "*" not in allowed_collections:
                if collection and collection != "all":
                    if collection in allowed_collections:
                        effective_collections = [collection]
                    else:
                        # User explicitly asked for a collection they are NOT allowed to access
                        return []
                else:
                    effective_collections = list(allowed_collections)
            elif collection and collection != "all":
                effective_collections = [collection]

            if effective_collections:
                if len(effective_collections) == 1:
                    where_filter = {"collection": effective_collections[0]}
                else:
                    where_filter = {"collection": {"$in": effective_collections}}

            n_results = min(max(top_k, 1), total_count)
            try:
                res = self._collection.query(
                    query_embeddings=[query_embedding],
                    n_results=n_results,
                    where=where_filter,
                    include=["documents", "metadatas", "distances"],
                )
            except Exception as exc:
                err_msg = str(exc)
                if "dimension" in err_msg.lower():
                    raise RuntimeError(
                        "Embedding dimension mismatch between indexed ChromaDB vectors and the active "
                        "embedding model. Restore the original EMBEDDING_PROVIDER/EMBEDDING_MODEL in .env "
                        "or clear data/chroma_db and re-index documents."
                    ) from exc
                logger.warning(f"Vector query error: {exc}")
                return []

        ids = (res.get("ids") or [[]])[0]
        docs = (res.get("documents") or [[]])[0]
        metas = (res.get("metadatas") or [[]])[0]
        dists = (res.get("distances") or [[]])[0]

        hits: List[Dict[str, Any]] = []
        for i, chunk_id in enumerate(ids):
            dist = float(dists[i]) if i < len(dists) else 1.0
            similarity = max(0.0, 1.0 - dist)
            hits.append(
                {
                    "chunk_id": chunk_id,
                    "text": docs[i] if i < len(docs) else "",
                    "metadata": metas[i] if i < len(metas) else {},
                    "vector_score": round(similarity, 4),
                }
            )
        return hits

    def total_chunks(self) -> int:
        with self._lock:
            return self._collection.count()

    def get_collections(self) -> List[str]:
        with self._lock:
            cols = sorted({rec.collection for rec in self._registry.values()})
        return cols if cols else ["default"]

    def health_check(self) -> str:
        try:
            _ = self._collection.count()
            return "healthy"
        except Exception:
            return "degraded"


vector_store = VectorStoreManager()
