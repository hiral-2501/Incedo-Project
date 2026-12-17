import React, { useEffect, useState } from 'react';
import { FlaskConical, Play, Download, CheckCircle2, XCircle } from 'lucide-react';
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
} from 'recharts';
import { api } from '../services/api';

export default function EvaluationPage() {
  const [runs, setRuns] = useState([]);
  const [selectedRun, setSelectedRun] = useState(null);
  const [prompts, setPrompts] = useState([]);
  const [promptVersion, setPromptVersion] = useState('');
  const [topK, setTopK] = useState(5);
  const [useHybrid, setUseHybrid] = useState(true);
  const [useReranking, setUseReranking] = useState(true);
  const [configLabel, setConfigLabel] = useState('');
  const [running, setRunning] = useState(false);

  const loadAll = async () => {
    const [resList, promptList] = await Promise.all([
      api.listEvaluationResults(),
      api.listPrompts(),
    ]);
    setRuns(resList || []);
    setPrompts(promptList || []);
    if (resList?.length && !selectedRun) {
      setSelectedRun(resList[0]);
    }
    if (promptList?.length && !promptVersion) {
      const active = promptList.find((p) => p.is_active) || promptList[0];
      setPromptVersion(active.version_id);
    }
  };

  useEffect(() => {
    loadAll();
  }, []);

  const handleRunEval = async () => {
    setRunning(true);
    try {
      const run = await api.runEvaluation({
        dataset_name: 'sample_dataset.json',
        prompt_version: promptVersion || null,
        top_k: topK,
        use_hybrid: useHybrid,
        use_reranking: useReranking,
        config_label: configLabel || null,
      });
      setRuns((prev) => [run, ...prev]);
      setSelectedRun(run);
    } catch (err) {
      alert(err.message);
    } finally {
      setRunning(false);
    }
  };

  const chartData = selectedRun
    ? [
        { metric: 'Faithfulness', score: Number((selectedRun.avg_faithfulness * 100).toFixed(1)) },
        { metric: 'Relevance', score: Number((selectedRun.avg_answer_relevance * 100).toFixed(1)) },
        { metric: 'Ctx Precision', score: Number((selectedRun.avg_context_precision * 100).toFixed(1)) },
        { metric: 'Ctx Recall', score: Number((selectedRun.avg_context_recall * 100).toFixed(1)) },
        { metric: 'Precision@K', score: Number((selectedRun.avg_precision_at_k * 100).toFixed(1)) },
        { metric: 'MRR', score: Number((selectedRun.avg_mrr * 100).toFixed(1)) },
      ]
    : [];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold text-white tracking-tight">Evaluation Center</h1>
        <p className="text-sm text-slate-400 mt-1">
          Automated RAGAS-aligned and IR evaluation executed against live retrieval and generation.
        </p>
      </div>

      {/* Runner Controls */}
      <div className="enterprise-card p-5 grid grid-cols-1 md:grid-cols-6 gap-3 items-end">
        <div className="md:col-span-2">
          <label className="text-xs text-slate-400 block mb-1">Prompt Version</label>
          <select
            value={promptVersion}
            onChange={(e) => setPromptVersion(e.target.value)}
            className="enterprise-input w-full text-xs"
          >
            {prompts.map((p) => (
              <option key={p.version_id} value={p.version_id}>
                {p.name}
              </option>
            ))}
          </select>
        </div>
        <div>
          <label className="text-xs text-slate-400 block mb-1">Top-K</label>
          <input
            type="number"
            min={1}
            max={15}
            value={topK}
            onChange={(e) => setTopK(Number(e.target.value))}
            className="enterprise-input w-full text-xs"
          />
        </div>
        <div>
          <label className="text-xs text-slate-400 block mb-1">Config Label</label>
          <input
            type="text"
            placeholder="e.g. Hybrid+Rerank"
            value={configLabel}
            onChange={(e) => setConfigLabel(e.target.value)}
            className="enterprise-input w-full text-xs"
          />
        </div>
        <div className="flex flex-col gap-1.5 text-xs text-slate-300">
          <label className="flex items-center gap-1.5">
            <input type="checkbox" checked={useHybrid} onChange={(e) => setUseHybrid(e.target.checked)} className="accent-blue-500" />
            Hybrid Search
          </label>
          <label className="flex items-center gap-1.5">
            <input type="checkbox" checked={useReranking} onChange={(e) => setUseReranking(e.target.checked)} className="accent-violet-500" />
            Reranking
          </label>
        </div>
        <button onClick={handleRunEval} disabled={running} className="btn-primary w-full">
          <Play className="w-4 h-4" />
          {running ? 'Running...' : 'Run Evaluation'}
        </button>
      </div>

      {selectedRun && (
        <>
          {/* Summary Metrics + Chart */}
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            <div className="enterprise-card p-5 space-y-4">
              <div className="flex items-center justify-between">
                <h3 className="text-sm font-semibold text-white">Run Summary</h3>
                <div className="flex items-center gap-2">
                  <button
                    onClick={() => api.downloadEvaluation(selectedRun.run_id, 'csv').catch((e) => alert(e.message))}
                    className="btn-secondary text-[11px] py-1 px-2.5"
                  >
                    <Download className="w-3 h-3" /> CSV
                  </button>
                  <button
                    onClick={() => api.downloadEvaluation(selectedRun.run_id, 'json').catch((e) => alert(e.message))}
                    className="btn-secondary text-[11px] py-1 px-2.5"
                  >
                    <Download className="w-3 h-3" /> JSON
                  </button>
                </div>
              </div>
              <div className="grid grid-cols-2 gap-3 text-xs">
                <div className="p-3 rounded-lg bg-[#090D16] border border-slate-800">
                  <span className="text-slate-400 block">Passed / Total</span>
                  <span className="text-lg font-semibold text-emerald-400">
                    {selectedRun.passed_cases} / {selectedRun.total_cases}
                  </span>
                </div>
                <div className="p-3 rounded-lg bg-[#090D16] border border-slate-800">
                  <span className="text-slate-400 block">Avg Latency</span>
                  <span className="text-lg font-semibold text-white">{selectedRun.avg_latency_ms} ms</span>
                </div>
                <div className="p-3 rounded-lg bg-[#090D16] border border-slate-800">
                  <span className="text-slate-400 block">Faithfulness</span>
                  <span className="text-lg font-semibold text-blue-400">
                    {(selectedRun.avg_faithfulness * 100).toFixed(1)}%
                  </span>
                </div>
                <div className="p-3 rounded-lg bg-[#090D16] border border-slate-800">
                  <span className="text-slate-400 block">Total Tokens</span>
                  <span className="text-lg font-semibold text-violet-400">{selectedRun.total_tokens}</span>
                </div>
              </div>
            </div>

            <div className="lg:col-span-2 enterprise-card p-5">
              <h3 className="text-sm font-semibold text-white mb-3">
                Metric Breakdown — <span className="text-blue-400 font-mono text-xs">{selectedRun.config_label}</span>
              </h3>
              <div className="h-52">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={chartData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                    <XAxis dataKey="metric" stroke="#64748B" fontSize={11} />
                    <YAxis domain={[0, 100]} stroke="#64748B" fontSize={11} />
                    <Tooltip
                      contentStyle={{ backgroundColor: '#0F1624', borderColor: '#1E293B', borderRadius: 8 }}
                    />
                    <Bar dataKey="score" fill="#3B82F6" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>

          {/* Case-Level Results */}
          <div className="enterprise-card overflow-hidden">
            <div className="p-4 border-b border-slate-800/80 text-sm font-semibold text-white">
              Test Case Results ({selectedRun.cases.length})
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-[#090D16] text-slate-400 uppercase tracking-wider border-b border-slate-800">
                  <tr>
                    <th className="px-4 py-3">Case</th>
                    <th className="px-4 py-3">Question</th>
                    <th className="px-4 py-3">Faithfulness</th>
                    <th className="px-4 py-3">Relevance</th>
                    <th className="px-4 py-3">Precision@K</th>
                    <th className="px-4 py-3">MRR</th>
                    <th className="px-4 py-3">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {selectedRun.cases.map((c) => (
                    <tr key={c.case_id} className="hover:bg-slate-800/30">
                      <td className="px-4 py-3 font-mono text-slate-400">{c.case_id}</td>
                      <td className="px-4 py-3 text-slate-200 max-w-md">
                        <div>{c.question}</div>
                        {c.failure_reason && (
                          <div className="text-[11px] text-rose-400 mt-1">{c.failure_reason}</div>
                        )}
                      </td>
                      <td className="px-4 py-3 font-mono">{(c.faithfulness * 100).toFixed(0)}%</td>
                      <td className="px-4 py-3 font-mono">{(c.answer_relevance * 100).toFixed(0)}%</td>
                      <td className="px-4 py-3 font-mono">{(c.precision_at_k * 100).toFixed(0)}%</td>
                      <td className="px-4 py-3 font-mono">{c.mrr.toFixed(2)}</td>
                      <td className="px-4 py-3">
                        {c.passed ? (
                          <span className="inline-flex items-center gap-1 text-emerald-400 font-medium">
                            <CheckCircle2 className="w-3.5 h-3.5" /> PASS
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-1 text-rose-400 font-medium">
                            <XCircle className="w-3.5 h-3.5" /> FAIL
                          </span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}

      {/* Historical Runs */}
      {runs.length > 0 && (
        <div className="enterprise-card p-5 space-y-3">
          <h3 className="text-sm font-semibold text-white">Historical Evaluation Runs</h3>
          <div className="space-y-2">
            {runs.map((r) => (
              <button
                key={r.run_id}
                onClick={() => setSelectedRun(r)}
                className={`w-full text-left p-3 rounded-lg border text-xs flex flex-wrap items-center justify-between gap-2 transition-colors ${
                  selectedRun?.run_id === r.run_id
                    ? 'bg-blue-600/10 border-blue-500/40'
                    : 'bg-[#090D16] border-slate-800 hover:border-slate-700'
                }`}
              >
                <div>
                  <span className="font-medium text-white">{r.config_label}</span>
                  <span className="text-slate-500 ml-2 font-mono">{r.run_id}</span>
                </div>
                <div className="flex items-center gap-4 font-mono text-slate-300">
                  <span>Faith: {(r.avg_faithfulness * 100).toFixed(0)}%</span>
                  <span>Rel: {(r.avg_answer_relevance * 100).toFixed(0)}%</span>
                  <span>MRR: {r.avg_mrr.toFixed(2)}</span>
                  <span className="text-slate-500">{new Date(r.timestamp).toLocaleString()}</span>
                </div>
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
