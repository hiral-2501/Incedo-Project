"""Schemas for prompt management, evaluation, guardrails, monitoring, and settings."""

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class PromptTemplateCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=100)
    description: str = ""
    system_prompt: str = Field(..., min_length=10, max_length=8000)
    user_prompt_template: str = Field(..., min_length=10, max_length=4000)
    temperature: float = Field(default=0.1, ge=0.0, le=1.0)
    top_k: int = Field(default=5, ge=1, le=20)
    max_context_tokens: int = Field(default=4000, ge=500, le=16000)


class PromptTemplateVersion(BaseModel):
    version_id: str
    name: str
    description: str
    system_prompt: str
    user_prompt_template: str
    temperature: float
    top_k: int
    max_context_tokens: int
    is_active: bool = False
    created_at: str


class PromptCompareRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=2000)
    version_ids: List[str] = Field(..., min_length=2, max_length=4)
    collection: Optional[str] = None


class EvaluationRunRequest(BaseModel):
    dataset_name: str = "sample_dataset.json"
    prompt_version: Optional[str] = None
    top_k: int = Field(default=5, ge=1, le=20)
    use_hybrid: bool = True
    use_reranking: bool = True
    config_label: Optional[str] = None


class EvaluationCaseResult(BaseModel):
    case_id: str
    question: str
    expected_answer: str
    generated_answer: str
    expected_sources: List[str]
    retrieved_sources: List[str]
    faithfulness: float
    answer_relevance: float
    context_precision: float
    context_recall: float
    precision_at_k: float
    recall_at_k: float = 1.0
    mrr: float
    latency_ms: float
    tokens_used: int
    passed: bool
    failure_reason: Optional[str] = None


class EvaluationRunResult(BaseModel):
    run_id: str
    timestamp: str
    config_label: str
    prompt_version: str
    top_k: int
    use_hybrid: bool
    use_reranking: bool
    total_cases: int
    passed_cases: int
    failed_cases: int
    avg_faithfulness: float
    avg_answer_relevance: float
    avg_context_precision: float
    avg_context_recall: float
    avg_precision_at_k: float
    avg_recall_at_k: float = 1.0
    avg_mrr: float
    avg_latency_ms: float
    total_tokens: int
    cases: List[EvaluationCaseResult]


class GuardrailCheckRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=8000)
    check_type: str = "input"  # "input" | "output"


class GuardrailEvent(BaseModel):
    id: str
    timestamp: str
    event_type: str
    severity: str
    blocked: bool
    reason: str
    input_preview: str
    user: str = "system"


class MonitoringMetricsResponse(BaseModel):
    total_queries: int
    total_documents: int
    total_chunks: int
    avg_response_time_ms: float
    avg_retrieval_latency_ms: float
    total_tokens_used: int
    failed_queries: int
    api_errors: int
    llm_errors: int
    guardrail_blocks: int
    latest_faithfulness: Optional[float] = None
    latest_precision_at_k: Optional[float] = None
    query_activity: List[Dict[str, Any]] = Field(default_factory=list)
    ingestion_activity: List[Dict[str, Any]] = Field(default_factory=list)
    evaluation_trends: List[Dict[str, Any]] = Field(default_factory=list)
    recent_queries: List[Dict[str, Any]] = Field(default_factory=list)
    recent_logs: List[Dict[str, Any]] = Field(default_factory=list)


class RuntimeSettingsUpdate(BaseModel):
    llm_provider: Optional[str] = None
    groq_model: Optional[str] = None
    openai_model: Optional[str] = None
    embedding_provider: Optional[str] = None
    embedding_model: Optional[str] = None
    default_chunk_size: Optional[int] = Field(default=None, ge=100, le=4000)
    default_chunk_overlap: Optional[int] = Field(default=None, ge=0, le=1000)
    default_top_k: Optional[int] = Field(default=None, ge=1, le=25)
    default_temperature: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    enable_hybrid_search: Optional[bool] = None
    enable_reranking: Optional[bool] = None
