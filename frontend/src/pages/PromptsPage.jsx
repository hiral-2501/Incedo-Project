import React, { useEffect, useState } from 'react';
import { Sliders, Check, Plus, GitCompare } from 'lucide-react';
import { api } from '../services/api';

export default function PromptsPage() {
  const [templates, setTemplates] = useState([]);
  const [showCreate, setShowCreate] = useState(false);
  const [form, setForm] = useState({
    name: '',
    description: '',
    system_prompt: '',
    user_prompt_template: '<UNTRUSTED_CONTEXT>\n{context}\n</UNTRUSTED_CONTEXT>\n\nQuestion: {question}',
    temperature: 0.1,
    top_k: 5,
    max_context_tokens: 4000,
  });

  const [compareQuery, setCompareQuery] = useState('What is the Severity 1 incident SLA?');
  const [compareIds, setCompareIds] = useState([]);
  const [compareResult, setCompareResult] = useState(null);
  const [comparing, setComparing] = useState(false);

  const loadPrompts = async () => {
    const data = await api.listPrompts();
    setTemplates(data);
    if (data.length >= 2 && compareIds.length === 0) {
      setCompareIds([data[0].version_id, data[1].version_id]);
    }
  };

  useEffect(() => {
    loadPrompts();
  }, []);

  const handleActivate = async (versionId) => {
    await api.activatePrompt(versionId);
    await loadPrompts();
  };

  const handleCreate = async (e) => {
    e.preventDefault();
    await api.createPrompt(form);
    setShowCreate(false);
    setForm({
      name: '',
      description: '',
      system_prompt: '',
      user_prompt_template: '<UNTRUSTED_CONTEXT>\n{context}\n</UNTRUSTED_CONTEXT>\n\nQuestion: {question}',
      temperature: 0.1,
      top_k: 5,
      max_context_tokens: 4000,
    });
    await loadPrompts();
  };

  const handleCompare = async () => {
    if (compareIds.length < 2 || !compareQuery.trim()) return;
    setComparing(true);
    try {
      const res = await api.comparePrompts({ query: compareQuery, version_ids: compareIds });
      setCompareResult(res);
    } catch (err) {
      alert(err.message);
    } finally {
      setComparing(false);
    }
  };

  const toggleCompareId = (id) => {
    setCompareIds((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id].slice(0, 3)
    );
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold text-white tracking-tight">Prompt Management</h1>
          <p className="text-sm text-slate-400 mt-1">
            Versioned system prompts, context window budgets, and side-by-side prompt comparison.
          </p>
        </div>
        <button onClick={() => setShowCreate(!showCreate)} className="btn-primary">
          <Plus className="w-4 h-4" />
          New Prompt Version
        </button>
      </div>

      {showCreate && (
        <form onSubmit={handleCreate} className="enterprise-card p-6 space-y-4">
          <h3 className="text-sm font-semibold text-white">Create Prompt Template Version</h3>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <input
              required
              placeholder="Template Name (e.g., Strict Compliance v2)"
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
              className="enterprise-input"
            />
            <input
              placeholder="Description"
              value={form.description}
              onChange={(e) => setForm({ ...form, description: e.target.value })}
              className="enterprise-input"
            />
          </div>
          <textarea
            required
            rows={4}
            placeholder="System Prompt..."
            value={form.system_prompt}
            onChange={(e) => setForm({ ...form, system_prompt: e.target.value })}
            className="enterprise-input w-full font-mono text-xs"
          />
          <textarea
            required
            rows={3}
            placeholder="User Prompt Template (must include {context} and {question})"
            value={form.user_prompt_template}
            onChange={(e) => setForm({ ...form, user_prompt_template: e.target.value })}
            className="enterprise-input w-full font-mono text-xs"
          />
          <div className="grid grid-cols-3 gap-4">
            <div>
              <label className="text-xs text-slate-400 block mb-1">Temperature</label>
              <input
                type="number"
                step="0.05"
                min="0"
                max="1"
                value={form.temperature}
                onChange={(e) => setForm({ ...form, temperature: Number(e.target.value) })}
                className="enterprise-input w-full"
              />
            </div>
            <div>
              <label className="text-xs text-slate-400 block mb-1">Top-K</label>
              <input
                type="number"
                min="1"
                max="20"
                value={form.top_k}
                onChange={(e) => setForm({ ...form, top_k: Number(e.target.value) })}
                className="enterprise-input w-full"
              />
            </div>
            <div>
              <label className="text-xs text-slate-400 block mb-1">Max Context Tokens</label>
              <input
                type="number"
                step="500"
                min="500"
                max="16000"
                value={form.max_context_tokens}
                onChange={(e) => setForm({ ...form, max_context_tokens: Number(e.target.value) })}
                className="enterprise-input w-full"
              />
            </div>
          </div>
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setShowCreate(false)} className="btn-secondary">
              Cancel
            </button>
            <button type="submit" className="btn-primary">
              Save Version
            </button>
          </div>
        </form>
      )}

      {/* Prompt Versions List */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        {templates.map((t) => (
          <div key={t.version_id} className="enterprise-card p-5 space-y-3">
            <div className="flex items-start justify-between gap-3">
              <div>
                <div className="flex items-center gap-2">
                  <span className="text-sm font-semibold text-white">{t.name}</span>
                  {t.is_active && (
                    <span className="px-2 py-0.5 rounded bg-emerald-500/15 text-emerald-400 text-[10px] font-medium">
                      ACTIVE
                    </span>
                  )}
                </div>
                <div className="text-xs font-mono text-slate-500 mt-0.5">{t.version_id}</div>
              </div>
              <div className="flex items-center gap-2">
                <label className="text-[11px] text-slate-400 flex items-center gap-1 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={compareIds.includes(t.version_id)}
                    onChange={() => toggleCompareId(t.version_id)}
                    className="accent-violet-500"
                  />
                  Compare
                </label>
                {!t.is_active && (
                  <button onClick={() => handleActivate(t.version_id)} className="btn-secondary text-xs py-1">
                    <Check className="w-3.5 h-3.5" />
                    Activate
                  </button>
                )}
              </div>
            </div>
            <p className="text-xs text-slate-400">{t.description}</p>
            <pre className="p-3 rounded-lg bg-[#090D16] border border-slate-800 text-[11px] text-slate-300 font-mono whitespace-pre-wrap max-h-36 overflow-y-auto">
              {t.system_prompt}
            </pre>
            <div className="flex items-center gap-4 text-[11px] font-mono text-slate-400">
              <span>Temp: {t.temperature}</span>
              <span>Top-K: {t.top_k}</span>
              <span>Max Tokens: {t.max_context_tokens}</span>
            </div>
          </div>
        ))}
      </div>

      {/* Prompt Comparison */}
      <div className="enterprise-card p-5 space-y-4">
        <div className="flex items-center gap-2 text-sm font-semibold text-white">
          <GitCompare className="w-4 h-4 text-violet-400" />
          Compare Prompt Versions & Inspect Constructed Context
        </div>
        <div className="flex flex-wrap gap-3">
          <input
            type="text"
            value={compareQuery}
            onChange={(e) => setCompareQuery(e.target.value)}
            placeholder="Enter a test query to compare selected prompt versions..."
            className="enterprise-input flex-1 min-w-[260px]"
          />
          <button onClick={handleCompare} disabled={comparing || compareIds.length < 2} className="btn-primary">
            {comparing ? 'Running Comparison...' : `Compare (${compareIds.length} selected)`}
          </button>
        </div>

        {compareResult && (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4 pt-2">
            {compareResult.comparisons.map((c) => (
              <div key={c.version_id} className="p-4 rounded-lg bg-[#090D16] border border-slate-800 space-y-2.5">
                <div className="flex items-center justify-between text-xs">
                  <span className="font-semibold text-blue-400">{c.name}</span>
                  <span className="font-mono text-slate-400">
                    {c.latency_ms}ms • {c.citations_count} citations
                  </span>
                </div>
                <div className="text-xs text-slate-200 whitespace-pre-wrap">{c.answer}</div>
                <details className="text-[11px] text-slate-400">
                  <summary className="cursor-pointer text-violet-400 hover:underline">
                    Inspect Constructed Prompt & Context
                  </summary>
                  <pre className="mt-2 p-2.5 rounded bg-slate-950 border border-slate-800 whitespace-pre-wrap max-h-48 overflow-y-auto font-mono">
                    {c.constructed_prompt_preview}
                  </pre>
                </details>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
