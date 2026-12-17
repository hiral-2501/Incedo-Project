
import React, { useEffect, useState } from 'react';
import {
  FileText,
  Layers,
  MessageSquare,
  Clock,
  ShieldCheck,
  Target,
  Cpu,
  Database,
  RefreshCw,
  Sparkles,
} from 'lucide-react';
import {
  ResponsiveContainer,
  AreaChart,
  Area,
  BarChart,
  Bar,
  LineChart,
  Line,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
} from 'recharts';
import StatCard from '../components/StatCard';
import { api } from '../services/api';

export default function OverviewPage({ onNavigate }) {
  const [stats, setStats] = useState(null);
  const [metrics, setMetrics] = useState(null);
  const [health, setHealth] = useState(null);
  const [loading, setLoading] = useState(true);
  const [loadingSamples, setLoadingSamples] = useState(false);

  const loadData = async () => {
    setLoading(true);
    try {
      const [s, m, h] = await Promise.all([
        api.knowledgeStats(),
        api.monitoringMetrics(),
        api.health(),
      ]);
      setStats(s);
      setMetrics(m);
      setHealth(h);
    } catch (e) {
      console.error(e);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const handleLoadSamples = async () => {
    setLoadingSamples(true);
    try {
      await api.loadSamples();
      await loadData();
    } catch (e) {
      alert(e.message);
    } finally {
      setLoadingSamples(false);
    }
  };

  if (loading && !metrics) {
    return <div className="text-slate-400 text-sm py-12 text-center">Loading platform telemetry...</div>;
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold text-white tracking-tight">Enterprise Overview</h1>
          <p className="text-sm text-slate-400 mt-1">
            Live knowledge repository metrics, RAG telemetry, and evaluation performance.
          </p>
        </div>
        <div className="flex items-center gap-2.5">
          {stats?.total_documents === 0 && (
            <button onClick={handleLoadSamples} disabled={loadingSamples} className="btn-primary">
              <Sparkles className="w-4 h-4" />
              {loadingSamples ? 'Ingesting Samples...' : 'Load Sample Knowledge Base'}
            </button>
          )}
          <button onClick={loadData} className="btn-secondary">
            <RefreshCw className="w-4 h-4" />
            Refresh
          </button>
        </div>
      </div>

      {/* Primary KPI Grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard
          title="Total Documents"
          value={stats?.total_documents ?? 0}
          subtitle={`${stats?.collections?.length ?? 1} active collections`}
          icon={FileText}
          accent="blue"
        />
        <StatCard
          title="Indexed Chunks"
          value={stats?.total_chunks ?? 0}
          subtitle={stats?.vector_db || 'ChromaDB'}
          icon={Layers}
          accent="violet"
        />
        <StatCard
          title="Total Queries"
          value={metrics?.total_queries ?? 0}
          subtitle={`${metrics?.failed_queries ?? 0} failed / blocked`}
          icon={MessageSquare}
          accent="emerald"
        />
        <StatCard
          title="Avg Response Time"
          value={`${metrics?.avg_response_time_ms ?? 0} ms`}
          subtitle={`Retrieval: ${metrics?.avg_retrieval_latency_ms ?? 0} ms`}
          icon={Clock}
          accent="amber"
        />
      </div>

      {/* Secondary KPI Grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard
          title="Faithfulness Score"
          value={
            metrics?.latest_faithfulness != null
              ? `${(metrics.latest_faithfulness * 100).toFixed(1)}%`
              : 'Not evaluated'
          }
          subtitle="Latest RAGAS-aligned run"
          icon={ShieldCheck}
          accent="emerald"
        />
        <StatCard
          title="Retrieval Precision@K"
          value={
            metrics?.latest_precision_at_k != null
              ? `${(metrics.latest_precision_at_k * 100).toFixed(1)}%`
              : 'Not evaluated'
          }
          subtitle="Hybrid Vector + BM25"
          icon={Target}
          accent="blue"
        />
        <StatCard
          title="Active Embedding Model"
          value={stats?.embedding_model || 'all-MiniLM-L6-v2'}
          subtitle={`Provider: ${stats?.embedding_provider || 'local'}`}
          icon={Cpu}
          accent="violet"
        />
        <StatCard
          title="Vector DB Status"
          value={(health?.vector_db || 'healthy').toUpperCase()}
          subtitle={`LLM: ${health?.llm_model || 'configured'}`}
          icon={Database}
          accent="emerald"
        />
      </div>

      {/* Charts Row */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="enterprise-card p-5">
          <h3 className="text-sm font-semibold text-white mb-4">Query Activity & Latency</h3>
          {metrics?.query_activity?.length ? (
            <div className="h-56">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={metrics.query_activity}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                  <XAxis dataKey="date" stroke="#64748B" fontSize={11} />
                  <YAxis stroke="#64748B" fontSize={11} />
                  <Tooltip
                    contentStyle={{ backgroundColor: '#0F1624', borderColor: '#1E293B', borderRadius: 8 }}
                  />
                  <Area type="monotone" dataKey="queries" stroke="#3B82F6" fill="#3B82F6" fillOpacity={0.2} />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <div className="h-56 flex items-center justify-center text-xs text-slate-500">
              No query activity recorded yet. Ask a question in AI Knowledge Assistant.
            </div>
          )}
        </div>

        <div className="enterprise-card p-5">
          <h3 className="text-sm font-semibold text-white mb-4">Document Ingestion Activity</h3>
          {metrics?.ingestion_activity?.length ? (
            <div className="h-56">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={metrics.ingestion_activity}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                  <XAxis dataKey="date" stroke="#64748B" fontSize={11} />
                  <YAxis stroke="#64748B" fontSize={11} />
                  <Tooltip
                    contentStyle={{ backgroundColor: '#0F1624', borderColor: '#1E293B', borderRadius: 8 }}
                  />
                  <Bar dataKey="chunks" fill="#8B5CF6" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <div className="h-56 flex items-center justify-center text-xs text-slate-500">
              No ingestion events yet. Upload documents or load the sample knowledge base.
            </div>
          )}
        </div>
      </div>

      {/* Evaluation Trends & Recent Activity */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="enterprise-card p-5">
          <div className="flex items-center justify-between mb-4">
            <h3 className="text-sm font-semibold text-white">RAG Evaluation Trends</h3>
            <button onClick={() => onNavigate('evaluation')} className="text-xs text-blue-400 hover:underline">
              Open Evaluation Center →
            </button>
          </div>
          {metrics?.evaluation_trends?.length ? (
            <div className="h-52">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={metrics.evaluation_trends}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                  <XAxis dataKey="config_label" stroke="#64748B" fontSize={10} />
                  <YAxis domain={[0, 1]} stroke="#64748B" fontSize={11} />
                  <Tooltip
                    contentStyle={{ backgroundColor: '#0F1624', borderColor: '#1E293B', borderRadius: 8 }}
                  />
                  <Line type="monotone" dataKey="faithfulness" stroke="#10B981" strokeWidth={2} />
                  <Line type="monotone" dataKey="precision_at_k" stroke="#3B82F6" strokeWidth={2} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <div className="h-52 flex items-center justify-center text-xs text-slate-500">
              Run an automated evaluation in the Evaluation Center to track quality trends.
            </div>
          )}
        </div>

        <div className="enterprise-card p-5">
          <h3 className="text-sm font-semibold text-white mb-4">Recent Queries</h3>
          {metrics?.recent_queries?.length ? (
            <div className="space-y-2.5 max-h-52 overflow-y-auto pr-1">
              {metrics.recent_queries.slice(0, 6).map((q) => (
                <div
                  key={q.query_id}
                  className="flex items-center justify-between gap-3 p-2.5 rounded-lg bg-[#090D16] border border-slate-800/70 text-xs"
                >
                  <span className="text-slate-200 truncate">{q.query_preview}</span>
                  <div className="flex items-center gap-2 shrink-0">
                    <span className="text-slate-400 font-mono">{q.latency_ms}ms</span>
                    <span
                      className={`px-2 py-0.5 rounded text-[10px] font-medium ${q.guardrail_blocked
                          ? 'bg-rose-500/15 text-rose-400'
                          : 'bg-emerald-500/15 text-emerald-400'
                        }`}
                    >
                      {q.guardrail_blocked ? 'BLOCKED' : 'OK'}
                    </span>
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <div className="h-52 flex items-center justify-center text-xs text-slate-500">
              No queries executed yet.
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
