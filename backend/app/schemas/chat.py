"""Schemas for RAG chat, citations, and history."""

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class SourceCitation(BaseModel):
    chunk_id: str
    document_id: str
    filename: str
    collection: str
    page_number: Optional[int] = None
    excerpt: str
    full_text: Optional[str] = None
    relevance_score: float
    vector_score: Optional[float] = None
    bm25_score: Optional[float] = None


class ChatRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=4000)
    session_id: str = Field(default="default-session", max_length=128)
    collection: Optional[str] = None
    top_k: Optional[int] = Field(default=None, ge=1, le=20)
    temperature: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    prompt_version: Optional[str] = None
    use_hybrid: Optional[bool] = None
    use_reranking: Optional[bool] = None
    stream: bool = False


class ChatResponse(BaseModel):
    query_id: str
    session_id: str
    query: str
    answer: str
    grounded: bool
    insufficient_context: bool = False
    citations: List[SourceCitation] = Field(default_factory=list)
    follow_up_questions: List[str] = Field(default_factory=list)
    guardrail_status: str = "passed"
    guardrail_warnings: List[str] = Field(default_factory=list)
    prompt_version: str
    constructed_prompt_preview: str
    model_used: str
    provider_used: str
    retrieval_latency_ms: float
    generation_latency_ms: float
    total_latency_ms: float
    token_usage: Dict[str, int] = Field(default_factory=dict)
    timestamp: str


class ChatMessageRecord(BaseModel):
    id: str
    session_id: str
    role: str  # "user" | "assistant"
    content: str
    citations: List[SourceCitation] = Field(default_factory=list)
    follow_up_questions: List[str] = Field(default_factory=list)
    grounded: Optional[bool] = None
    guardrail_status: Optional[str] = None
    model_used: Optional[str] = None
    latency_ms: Optional[float] = None
    timestamp: str
