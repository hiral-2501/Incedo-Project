import React, { useEffect, useState } from 'react';
import { Activity, RefreshCw, AlertTriangle, Cpu, Clock } from 'lucide-react';
import StatCard from '../components/StatCard';
import { api } from '../services/api';

export default function MonitoringPage() {
  const [metrics, setMetrics] = useState(null);

  const load = async () => {
    const m = await api.monitoringMetrics();
    setMetrics(m);
  };

  useEffect(() => {
    load();
  }, []);

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold text-white tracking-tight">Observability & Monitoring</h1>
          <p className="text-sm text-slate-400 mt-1">
            Real-time query latency, token consumption, error tracking, and redacted structured logs.
          </p>
        </div>
        <button onClick={load} className="btn-secondary">
          <RefreshCw className="w-4 h-4" />
          Refresh
        </button>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard
          title="Total Tokens Used"
          value={(metrics?.total_tokens_used ?? 0).toLocaleString()}
          subtitle="Across all RAG queries"
          icon={Cpu}
          accent="violet"
        />
        <StatCard
          title="Avg Retrieval Latency"
          value={`${metrics?.avg_retrieval_latency_ms ?? 0} ms`}
          subtitle="Vector + BM25 + Rerank"
          icon={Clock}
          accent="blue"
        />
        <StatCard
          title="API Errors"
          value={metrics?.api_errors ?? 0}
          subtitle={`LLM Errors: ${metrics?.llm_errors ?? 0}`}
          icon={AlertTriangle}
          accent="amber"
        />
        <StatCard
          title="Guardrail Blocks"
          value={metrics?.guardrail_blocks ?? 0}
          subtitle={`Failed Queries: ${metrics?.failed_queries ?? 0}`}
          icon={Activity}
          accent="emerald"
        />
      </div>

      <div className="enterprise-card overflow-hidden">
        <div className="p-4 border-b border-slate-800/80 text-sm font-semibold text-white">
          Structured Telemetry Log (Secrets & PII Redacted)
        </div>
        <div className="divide-y divide-slate-800/70 max-h-[420px] overflow-y-auto font-mono text-xs">
          {!metrics?.recent_logs?.length ? (
            <div className="p-8 text-center text-slate-500">No telemetry events recorded yet.</div>
          ) : (
            metrics.recent_logs.map((log, idx) => (
              <div key={idx} className="px-4 py-2.5 flex flex-wrap items-center gap-3 hover:bg-slate-800/20">
                <span className="text-slate-500">{new Date(log.timestamp).toLocaleTimeString()}</span>
                <span
                  className={`px-1.5 py-0.5 rounded text-[10px] font-semibold ${
                    log.level === 'ERROR'
                      ? 'bg-rose-500/15 text-rose-400'
                      : log.level === 'WARN'
                      ? 'bg-amber-500/15 text-amber-400'
                      : 'bg-blue-500/15 text-blue-400'
                  }`}
                >
                  {log.level}
                </span>
                <span className="text-violet-400">[{log.event}]</span>
                <span className="text-slate-200">{log.message}</span>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
