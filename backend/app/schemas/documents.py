"""Schemas for document ingestion and knowledge repository."""

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class DocumentRecord(BaseModel):
    document_id: str
    filename: str
    file_type: str
    size_bytes: int
    content_hash: str
    collection: str = "default"
    upload_timestamp: str
    status: str  # "indexed", "duplicate", "failed"
    chunk_count: int = 0
    page_count: Optional[int] = None
    chunk_size: int = 800
    chunk_overlap: int = 150
    embedding_model: str = ""
    error_message: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)


class DocumentUploadResponse(BaseModel):
    uploaded: List[DocumentRecord]
    duplicates_skipped: List[str] = Field(default_factory=list)
    errors: List[Dict[str, str]] = Field(default_factory=list)


class DocumentListResponse(BaseModel):
    documents: List[DocumentRecord]
    total: int


class KnowledgeStatsResponse(BaseModel):
    total_documents: int
    total_chunks: int
    collections: List[str]
    embedding_provider: str
    embedding_model: str
    vector_db: str = "ChromaDB (Persistent)"
    vector_db_status: str = "healthy"
    storage_path: str
    documents_by_type: Dict[str, int] = Field(default_factory=dict)


class KnowledgeSearchRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=1000)
    top_k: int = Field(default=5, ge=1, le=20)
    collection: Optional[str] = None


class KnowledgeSearchHit(BaseModel):
    chunk_id: str
    document_id: str
    filename: str
    collection: str
    page_number: Optional[int] = None
    content: str
    score: float
    vector_score: Optional[float] = None
    bm25_score: Optional[float] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)


class KnowledgeSearchResponse(BaseModel):
    query: str
    results: List[KnowledgeSearchHit]
    latency_ms: float
