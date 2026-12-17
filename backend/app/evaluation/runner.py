"""Automated evaluation runner executing real queries and persisting historical runs."""

import csv
import io
import json
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

from app.core.config import settings
from app.evaluation.metrics import (
    compute_answer_relevance,
    compute_context_precision,
    compute_context_recall,
    compute_faithfulness,
    compute_mrr,
    compute_precision_at_k,
    compute_recall_at_k,
)
from app.monitoring.tracker import monitoring_tracker
from app.rag.pipeline import rag_pipeline
from app.rag.prompts import prompt_manager
from app.schemas.chat import ChatRequest
from app.schemas.common import EvaluationCaseResult, EvaluationRunRequest, EvaluationRunResult


class EvaluationRunner:
    """Executes test datasets against the live RAG pipeline and records evaluation runs."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._history_path: Path = settings.EVALUATION_DIR / "evaluation_history.json"
        self._runs: List[EvaluationRunResult] = self._load_history()

    def _load_history(self) -> List[EvaluationRunResult]:
        if not self._history_path.exists():
            return []
        try:
            raw = json.loads(self._history_path.read_text(encoding="utf-8"))
            return [EvaluationRunResult(**item) for item in raw]
        except Exception:
            return []

    def _save_history(self) -> None:
        self._history_path.write_text(
            json.dumps([r.model_dump() for r in self._runs], indent=2),
            encoding="utf-8",
        )

    def load_dataset(self, dataset_name: str = "sample_dataset.json") -> List[dict]:
        path = settings.EVALUATION_DIR / Path(dataset_name).name
        if not path.exists():
            raise FileNotFoundError(f"Evaluation dataset '{dataset_name}' not found.")
        return json.loads(path.read_text(encoding="utf-8"))

    def run_evaluation(self, req: EvaluationRunRequest, username: str = "system") -> EvaluationRunResult:
        dataset = self.load_dataset(req.dataset_name)
        prompt_ver = req.prompt_version or prompt_manager.get_active().version_id
        run_id = f"eval_{uuid.uuid4().hex[:10]}"
        label = req.config_label or f"{prompt_ver} | k={req.top_k} | hybrid={req.use_hybrid}"

        cases: List[EvaluationCaseResult] = []
        for idx, item in enumerate(dataset, start=1):
            case_id = item.get("id", f"case_{idx}")
            question = item["question"]
            expected_answer = item["expected_answer"]
            expected_sources = item.get("expected_sources", [])

            chat_resp = rag_pipeline.run(
                ChatRequest(
                    query=question,
                    session_id=f"eval-{run_id}",
                    top_k=req.top_k,
                    prompt_version=prompt_ver,
                    use_hybrid=req.use_hybrid,
                    use_reranking=req.use_reranking,
                ),
                username=username,
                allowed_collections=["*"],
            )

            retrieved_sources = [c.filename for c in chat_resp.citations]
            context_texts = [c.full_text or c.excerpt for c in chat_resp.citations]

            faith = compute_faithfulness(chat_resp.answer, context_texts)
            ans_rel = compute_answer_relevance(question, chat_resp.answer, expected_answer)
            ctx_prec = compute_context_precision(retrieved_sources, expected_sources)
            ctx_rec = compute_context_recall(expected_answer, context_texts)
            p_at_k = compute_precision_at_k(retrieved_sources, expected_sources)
            rec_at_k = compute_recall_at_k(retrieved_sources, expected_sources)
            mrr = compute_mrr(retrieved_sources, expected_sources)

            passed = faith >= 0.45 and ans_rel >= 0.35 and (not expected_sources or mrr > 0.0)
            failure_reason = None
            if not passed:
                reasons = []
                if faith < 0.45:
                    reasons.append(f"Low faithfulness ({faith:.2f})")
                if ans_rel < 0.35:
                    reasons.append(f"Low answer relevance ({ans_rel:.2f})")
                if expected_sources and mrr == 0.0:
                    reasons.append("Expected source document not retrieved")
                failure_reason = "; ".join(reasons)

            cases.append(
                EvaluationCaseResult(
                    case_id=case_id,
                    question=question,
                    expected_answer=expected_answer,
                    generated_answer=chat_resp.answer,
                    expected_sources=expected_sources,
                    retrieved_sources=retrieved_sources,
                    faithfulness=faith,
                    answer_relevance=ans_rel,
                    context_precision=ctx_prec,
                    context_recall=ctx_rec,
                    precision_at_k=p_at_k,
                    recall_at_k=rec_at_k,
                    mrr=mrr,
                    latency_ms=chat_resp.total_latency_ms,
                    tokens_used=chat_resp.token_usage.get("total_tokens", 0),
                    passed=passed,
                    failure_reason=failure_reason,
                )
            )

        n = max(1, len(cases))
        result = EvaluationRunResult(
            run_id=run_id,
            timestamp=datetime.now(timezone.utc).isoformat(),
            config_label=label,
            prompt_version=prompt_ver,
            top_k=req.top_k,
            use_hybrid=req.use_hybrid,
            use_reranking=req.use_reranking,
            total_cases=len(cases),
            passed_cases=sum(1 for c in cases if c.passed),
            failed_cases=sum(1 for c in cases if not c.passed),
            avg_faithfulness=round(sum(c.faithfulness for c in cases) / n, 4),
            avg_answer_relevance=round(sum(c.answer_relevance for c in cases) / n, 4),
            avg_context_precision=round(sum(c.context_precision for c in cases) / n, 4),
            avg_context_recall=round(sum(c.context_recall for c in cases) / n, 4),
            avg_precision_at_k=round(sum(c.precision_at_k for c in cases) / n, 4),
            avg_recall_at_k=round(sum(c.recall_at_k for c in cases) / n, 4),
            avg_mrr=round(sum(c.mrr for c in cases) / n, 4),
            avg_latency_ms=round(sum(c.latency_ms for c in cases) / n, 2),
            total_tokens=sum(c.tokens_used for c in cases),
            cases=cases,
        )

        with self._lock:
            self._runs.insert(0, result)
            self._runs = self._runs[:30]
            self._save_history()

        monitoring_tracker.record_eval_snapshot(
            run_id=result.run_id,
            config_label=result.config_label,
            faithfulness=result.avg_faithfulness,
            answer_relevance=result.avg_answer_relevance,
            precision_at_k=result.avg_precision_at_k,
            mrr=result.avg_mrr,
        )
        return result

    def list_results(self) -> List[EvaluationRunResult]:
        with self._lock:
            return list(self._runs)

    def get_run(self, run_id: str) -> Optional[EvaluationRunResult]:
        with self._lock:
            for r in self._runs:
                if r.run_id == run_id:
                    return r
            return None

    def export_csv(self, run_id: str) -> Optional[str]:
        run = self.get_run(run_id)
        if not run:
            return None
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(
            [
                "case_id",
                "question",
                "expected_sources",
                "retrieved_sources",
                "faithfulness",
                "answer_relevance",
                "context_precision",
                "context_recall",
                "precision_at_k",
                "mrr",
                "latency_ms",
                "tokens_used",
                "passed",
                "failure_reason",
            ]
        )
        for c in run.cases:
            writer.writerow(
                [
                    c.case_id,
                    c.question,
                    "; ".join(c.expected_sources),
                    "; ".join(c.retrieved_sources),
                    c.faithfulness,
                    c.answer_relevance,
                    c.context_precision,
                    c.context_recall,
                    c.precision_at_k,
                    c.mrr,
                    c.latency_ms,
                    c.tokens_used,
                    c.passed,
                    c.failure_reason or "",
                ]
            )
        return buf.getvalue()


evaluation_runner = EvaluationRunner()
