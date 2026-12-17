"""Document ingestion and knowledge repository endpoints."""

from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status

from app.core.config import settings
from app.core.security import Role, UserContext, can_access_collection, get_current_user, require_roles
from app.embeddings.provider import embedding_provider
from app.ingestion.pipeline import ingest_file
from app.monitoring.tracker import monitoring_tracker
from app.retrieval.hybrid import hybrid_retriever
from app.schemas.documents import (
    DocumentListResponse,
    DocumentRecord,
    DocumentUploadResponse,
    KnowledgeSearchHit,
    KnowledgeSearchRequest,
    KnowledgeSearchResponse,
    KnowledgeStatsResponse,
)
from app.vectorstore.chroma_store import vector_store

router = APIRouter(tags=["Documents & Knowledge Repository"])


@router.post("/api/documents/upload", response_model=DocumentUploadResponse)
async def upload_documents(
    files: List[UploadFile] = File(...),
    collection: str = Form("default"),
    chunk_size: int = Form(settings.DEFAULT_CHUNK_SIZE),
    chunk_overlap: int = Form(settings.DEFAULT_CHUNK_OVERLAP),
    user: UserContext = Depends(require_roles(Role.ADMIN, Role.ANALYST)),
):
    if not can_access_collection(user, collection):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to collection.")

    uploaded: List[DocumentRecord] = []
    duplicates_skipped: List[str] = []
    errors: List[dict[str, str]] = []

    max_bytes = settings.MAX_FILE_SIZE_MB * 1024 * 1024
    for f in files:
        filename = f.filename or "unnamed_document"
        try:
            chunks_buf = bytearray()
            while True:
                part = await f.read(65536)
                if not part:
                    break
                chunks_buf.extend(part)
                if len(chunks_buf) > max_bytes:
                    raise ValueError(
                        f"File '{filename}' exceeds maximum size limit of {settings.MAX_FILE_SIZE_MB} MB."
                    )
            content = bytes(chunks_buf)
            rec = ingest_file(
                file_bytes=content,
                filename=filename,
                collection=collection,
                chunk_size=chunk_size,
                chunk_overlap=chunk_overlap,
            )
            if rec.status == "duplicate":
                duplicates_skipped.append(filename)
            else:
                uploaded.append(rec)
        except Exception as exc:
            monitoring_tracker.record_api_error(f"Upload failed for {filename}: {exc}")
            errors.append({"filename": filename, "error": str(exc)})

    return DocumentUploadResponse(
        uploaded=uploaded,
        duplicates_skipped=duplicates_skipped,
        errors=errors,
    )


@router.post("/api/documents/load-samples", response_model=DocumentUploadResponse)
async def load_sample_documents(
    user: UserContext = Depends(require_roles(Role.ADMIN, Role.ANALYST)),
):
    """Ingest bundled Incedo sample documents from data/sample_docs/."""
    uploaded: List[DocumentRecord] = []
    duplicates_skipped: List[str] = []
    errors: List[dict[str, str]] = []

    if not settings.SAMPLE_DOCS_DIR.exists():
        return DocumentUploadResponse(uploaded=[], duplicates_skipped=[], errors=[])

    for path in sorted(settings.SAMPLE_DOCS_DIR.iterdir()):
        if not path.is_file():
            continue
        col = "security" if "security" in path.name.lower() else (
            "engineering" if "architecture" in path.name.lower() or "handbook" in path.name.lower() else "general"
        )
        try:
            rec = ingest_file(
                file_bytes=path.read_bytes(),
                filename=path.name,
                collection=col,
            )
            if rec.status == "duplicate":
                duplicates_skipped.append(path.name)
            else:
                uploaded.append(rec)
        except Exception as exc:
            errors.append({"filename": path.name, "error": str(exc)})

    return DocumentUploadResponse(
        uploaded=uploaded,
        duplicates_skipped=duplicates_skipped,
        errors=errors,
    )


@router.get("/api/documents", response_model=DocumentListResponse)
async def list_documents(
    file_type: Optional[str] = Query(default=None),
    collection: Optional[str] = Query(default=None),
    date_from: Optional[str] = Query(default=None),
    user: UserContext = Depends(get_current_user),
):
    docs = vector_store.list_documents(file_type=file_type, collection=collection, date_from=date_from)
    docs = [d for d in docs if can_access_collection(user, d.collection)]
    return DocumentListResponse(documents=docs, total=len(docs))


@router.delete("/api/documents/{document_id}")
async def delete_document(
    document_id: str,
    user: UserContext = Depends(require_roles(Role.ADMIN, Role.ANALYST)),
):
    doc = vector_store.get_document(document_id)
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    if not can_access_collection(user, doc.collection):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")
    deleted = vector_store.delete_document(document_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    return {"status": "deleted", "document_id": document_id}


@router.get("/api/knowledge/stats", response_model=KnowledgeStatsResponse)
async def knowledge_stats(user: UserContext = Depends(get_current_user)):
    docs = [d for d in vector_store.list_documents() if can_access_collection(user, d.collection)]
    by_type: dict[str, int] = {}
    for d in docs:
        by_type[d.file_type] = by_type.get(d.file_type, 0) + 1
    return KnowledgeStatsResponse(
        total_documents=len(docs),
        total_chunks=vector_store.total_chunks(),
        collections=vector_store.get_collections(),
        embedding_provider=embedding_provider.active_provider,
        embedding_model=embedding_provider.active_model_name,
        vector_db="ChromaDB (Persistent)",
        vector_db_status=vector_store.health_check(),
        storage_path=str(settings.CHROMA_DIR),
        documents_by_type=by_type,
    )


@router.post("/api/knowledge/search", response_model=KnowledgeSearchResponse)
async def search_knowledge(
    req: KnowledgeSearchRequest,
    user: UserContext = Depends(get_current_user),
):
    if req.collection and req.collection != "all" and not can_access_collection(user, req.collection):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to collection.")

    hits, latency_ms = hybrid_retriever.retrieve(
        query=req.query,
        top_k=req.top_k,
        collection=req.collection,
        allowed_collections=user.allowed_collections,
    )
    results = [
        KnowledgeSearchHit(
            chunk_id=h["chunk_id"],
            document_id=str(h.get("metadata", {}).get("document_id", "")),
            filename=str(h.get("metadata", {}).get("filename", "unknown")),
            collection=str(h.get("metadata", {}).get("collection", "default")),
            page_number=h.get("metadata", {}).get("page_number"),
            content=h["text"],
            score=float(h.get("score", 0.0)),
            vector_score=h.get("vector_score"),
            bm25_score=h.get("bm25_score"),
            metadata=h.get("metadata", {}),
        )
        for h in hits
    ]
    return KnowledgeSearchResponse(query=req.query, results=results, latency_ms=latency_ms)
