"""SQLite-backed observability tracker for queries, ingestions, errors, and evaluation trends."""

import sqlite3
import threading
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from app.core.config import settings
from app.core.logging_config import redact_sensitive


class MonitoringTracker:
    """Persists operational telemetry to SQLite for real-time observability dashboards."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._db_path = settings.MONITORING_DB_PATH
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self._db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._lock, self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS query_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    query_id TEXT NOT NULL,
                    query_preview TEXT NOT NULL,
                    latency_ms REAL NOT NULL,
                    retrieval_latency_ms REAL NOT NULL,
                    tokens_used INTEGER NOT NULL,
                    success INTEGER NOT NULL,
                    guardrail_blocked INTEGER NOT NULL DEFAULT 0,
                    error_type TEXT,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS ingestion_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    document_id TEXT NOT NULL,
                    filename TEXT NOT NULL,
                    file_type TEXT NOT NULL,
                    chunk_count INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS error_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    category TEXT NOT NULL,
                    message TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS eval_snapshots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_id TEXT NOT NULL,
                    config_label TEXT NOT NULL,
                    faithfulness REAL NOT NULL,
                    answer_relevance REAL NOT NULL,
                    precision_at_k REAL NOT NULL,
                    mrr REAL NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )

    def record_query(
        self,
        query_id: str,
        query_preview: str,
        latency_ms: float,
        retrieval_latency_ms: float,
        tokens_used: int,
        success: bool,
        guardrail_blocked: bool = False,
        error_type: Optional[str] = None,
    ) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO query_events
                (query_id, query_preview, latency_ms, retrieval_latency_ms, tokens_used, success, guardrail_blocked, error_type, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    query_id,
                    redact_sensitive(query_preview),
                    latency_ms,
                    retrieval_latency_ms,
                    tokens_used,
                    1 if success else 0,
                    1 if guardrail_blocked else 0,
                    error_type,
                    now,
                ),
            )

    def record_ingestion(
        self,
        document_id: str,
        filename: str,
        file_type: str,
        chunk_count: int,
        status: str,
    ) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO ingestion_events (document_id, filename, file_type, chunk_count, status, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (document_id, filename, file_type, chunk_count, status, now),
            )

    def record_api_error(self, message: str) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT INTO error_events (category, message, created_at) VALUES (?, ?, ?)",
                ("api_error", redact_sensitive(message[:240]), now),
            )

    def record_llm_error(self, message: str = "LLM provider invocation failed") -> None:
        now = datetime.now(timezone.utc).isoformat()
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT INTO error_events (category, message, created_at) VALUES (?, ?, ?)",
                ("llm_error", redact_sensitive(message[:240]), now),
            )

    def record_eval_snapshot(
        self,
        run_id: str,
        config_label: str,
        faithfulness: float,
        answer_relevance: float,
        precision_at_k: float,
        mrr: float,
    ) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO eval_snapshots (run_id, config_label, faithfulness, answer_relevance, precision_at_k, mrr, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (run_id, config_label, faithfulness, answer_relevance, precision_at_k, mrr, now),
            )

    def get_summary(self, total_documents: int, total_chunks: int) -> Dict[str, Any]:
        with self._lock, self._connect() as conn:
            q_stats = conn.execute(
                """
                SELECT
                    COUNT(*) AS total_queries,
                    COALESCE(AVG(latency_ms), 0) AS avg_latency,
                    COALESCE(AVG(retrieval_latency_ms), 0) AS avg_ret_latency,
                    COALESCE(SUM(tokens_used), 0) AS total_tokens,
                    COALESCE(SUM(CASE WHEN success = 0 THEN 1 ELSE 0 END), 0) AS failed_queries,
                    COALESCE(SUM(guardrail_blocked), 0) AS guardrail_blocks
                FROM query_events
                """
            ).fetchone()

            api_errors = conn.execute(
                "SELECT COUNT(*) FROM error_events WHERE category = 'api_error'"
            ).fetchone()[0]
            llm_errors = conn.execute(
                "SELECT COUNT(*) FROM error_events WHERE category = 'llm_error'"
            ).fetchone()[0]

            query_activity = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT substr(created_at, 1, 10) AS date,
                           COUNT(*) AS queries,
                           ROUND(AVG(latency_ms), 1) AS avg_latency_ms
                    FROM query_events
                    GROUP BY substr(created_at, 1, 10)
                    ORDER BY date ASC
                    LIMIT 14
                    """
                ).fetchall()
            ]

            ingestion_activity = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT substr(created_at, 1, 10) AS date,
                           COUNT(*) AS documents,
                           COALESCE(SUM(chunk_count), 0) AS chunks
                    FROM ingestion_events
                    GROUP BY substr(created_at, 1, 10)
                    ORDER BY date ASC
                    LIMIT 14
                    """
                ).fetchall()
            ]

            eval_trends = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT run_id, config_label, faithfulness, answer_relevance, precision_at_k, mrr, created_at
                    FROM eval_snapshots
                    ORDER BY id ASC
                    LIMIT 20
                    """
                ).fetchall()
            ]

            recent_queries = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT query_id, query_preview, latency_ms, retrieval_latency_ms, tokens_used, success, guardrail_blocked, created_at
                    FROM query_events
                    ORDER BY id DESC
                    LIMIT 15
                    """
                ).fetchall()
            ]

            recent_ingestions = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT document_id, filename, file_type, chunk_count, status, created_at
                    FROM ingestion_events
                    ORDER BY id DESC
                    LIMIT 10
                    """
                ).fetchall()
            ]

            recent_errors = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT category, message, created_at
                    FROM error_events
                    ORDER BY id DESC
                    LIMIT 15
                    """
                ).fetchall()
            ]

        latest_faithfulness = eval_trends[-1]["faithfulness"] if eval_trends else None
        latest_precision = eval_trends[-1]["precision_at_k"] if eval_trends else None

        # Combine recent logs
        logs: List[Dict[str, Any]] = []
        for q in recent_queries[:8]:
            logs.append(
                {
                    "timestamp": q["created_at"],
                    "level": "WARN" if q["guardrail_blocked"] else ("INFO" if q["success"] else "ERROR"),
                    "event": "rag_query",
                    "message": f"Query '{q['query_preview']}' ({q['latency_ms']:.1f}ms, {q['tokens_used']} tok)",
                }
            )
        for ing in recent_ingestions[:6]:
            logs.append(
                {
                    "timestamp": ing["created_at"],
                    "level": "INFO",
                    "event": "document_ingestion",
                    "message": f"Indexed {ing['filename']} ({ing['chunk_count']} chunks)",
                }
            )
        for err in recent_errors[:6]:
            logs.append(
                {
                    "timestamp": err["created_at"],
                    "level": "ERROR",
                    "event": err["category"],
                    "message": err["message"],
                }
            )
        logs.sort(key=lambda x: x["timestamp"], reverse=True)

        return {
            "total_queries": int(q_stats["total_queries"]),
            "total_documents": total_documents,
            "total_chunks": total_chunks,
            "avg_response_time_ms": round(float(q_stats["avg_latency"]), 2),
            "avg_retrieval_latency_ms": round(float(q_stats["avg_ret_latency"]), 2),
            "total_tokens_used": int(q_stats["total_tokens"]),
            "failed_queries": int(q_stats["failed_queries"]),
            "api_errors": int(api_errors),
            "llm_errors": int(llm_errors),
            "guardrail_blocks": int(q_stats["guardrail_blocks"]),
            "latest_faithfulness": latest_faithfulness,
            "latest_precision_at_k": latest_precision,
            "query_activity": query_activity,
            "ingestion_activity": ingestion_activity,
            "evaluation_trends": eval_trends,
            "recent_queries": recent_queries,
            "recent_ingestions": recent_ingestions,
            "recent_logs": logs[:20],
        }


monitoring_tracker = MonitoringTracker()
