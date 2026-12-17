import React, { useEffect, useState } from 'react';
import { Settings as SettingsIcon, Save, CheckCircle2 } from 'lucide-react';
import { api } from '../services/api';

export default function SettingsPage({ user }) {
  const [cfg, setCfg] = useState(null);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    api.getSettings().then(setCfg).catch(console.error);
  }, []);

  const handleSave = async (e) => {
    e.preventDefault();
    setSaved(false);
    setError('');
    try {
      const updated = await api.updateSettings({
        llm_provider: cfg.llm_provider,
        groq_model: cfg.groq_model,
        openai_model: cfg.openai_model,
        embedding_provider: cfg.embedding_provider,
        embedding_model: cfg.embedding_model,
        default_chunk_size: Number(cfg.default_chunk_size),
        default_chunk_overlap: Number(cfg.default_chunk_overlap),
        default_top_k: Number(cfg.default_top_k),
        default_temperature: Number(cfg.default_temperature),
        enable_hybrid_search: cfg.enable_hybrid_search,
        enable_reranking: cfg.enable_reranking,
      });
      setCfg(updated);
      setSaved(true);
    } catch (err) {
      setError(err.message);
    }
  };

  if (!cfg) return <div className="text-sm text-slate-400">Loading settings...</div>;

  const isAdmin = user?.role === 'admin';

  return (
    <div className="space-y-6 max-w-4xl">
      <div>
        <h1 className="text-2xl font-semibold text-white tracking-tight">Platform Settings</h1>
        <p className="text-sm text-slate-400 mt-1">
          Configure LLM providers, embedding models, retrieval parameters, and chunking defaults.
        </p>
      </div>

      <form onSubmit={handleSave} className="enterprise-card p-6 space-y-6">
        <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
          <div>
            <label className="text-xs text-slate-400 block mb-1.5">LLM Provider</label>
            <select
              disabled={!isAdmin}
              value={cfg.llm_provider}
              onChange={(e) => setCfg({ ...cfg, llm_provider: e.target.value })}
              className="enterprise-input w-full"
            >
              <option value="groq">Groq ({cfg.groq_key_configured ? 'Key Configured' : 'Missing Key'})</option>
              <option value="openai">OpenAI ({cfg.openai_key_configured ? 'Key Configured' : 'Missing Key'})</option>
              <option value="fallback">Local Grounded Fallback</option>
            </select>
          </div>

          <div>
            <label className="text-xs text-slate-400 block mb-1.5">Groq Model</label>
            <input
              disabled={!isAdmin}
              value={cfg.groq_model}
              onChange={(e) => setCfg({ ...cfg, groq_model: e.target.value })}
              className="enterprise-input w-full font-mono text-xs"
            />
          </div>

          <div>
            <label className="text-xs text-slate-400 block mb-1.5">Embedding Provider</label>
            <select
              disabled={!isAdmin}
              value={cfg.embedding_provider}
              onChange={(e) => setCfg({ ...cfg, embedding_provider: e.target.value })}
              className="enterprise-input w-full"
            >
              <option value="sentence_transformers">SentenceTransformers (Local)</option>
              <option value="openai">OpenAI Embeddings</option>
              <option value="local_tfidf">Deterministic Local Hash (Fast Offline)</option>
            </select>
          </div>

          <div>
            <label className="text-xs text-slate-400 block mb-1.5">Embedding Model</label>
            <input
              disabled={!isAdmin}
              value={cfg.embedding_model}
              onChange={(e) => setCfg({ ...cfg, embedding_model: e.target.value })}
              className="enterprise-input w-full font-mono text-xs"
            />
          </div>

          <div>
            <label className="text-xs text-slate-400 block mb-1.5">Default Top-K</label>
            <input
              type="number"
              disabled={!isAdmin}
              value={cfg.default_top_k}
              onChange={(e) => setCfg({ ...cfg, default_top_k: e.target.value })}
              className="enterprise-input w-full"
            />
          </div>

          <div>
            <label className="text-xs text-slate-400 block mb-1.5">Default Temperature</label>
            <input
              type="number"
              step="0.05"
              min="0"
              max="1"
              disabled={!isAdmin}
              value={cfg.default_temperature}
              onChange={(e) => setCfg({ ...cfg, default_temperature: e.target.value })}
              className="enterprise-input w-full"
            />
          </div>
        </div>

        <div className="flex flex-wrap gap-6 pt-2">
          <label className="flex items-center gap-2 text-sm text-slate-200">
            <input
              type="checkbox"
              disabled={!isAdmin}
              checked={cfg.enable_hybrid_search}
              onChange={(e) => setCfg({ ...cfg, enable_hybrid_search: e.target.checked })}
              className="accent-blue-500"
            />
            Enable Hybrid Search (Vector + BM25)
          </label>
          <label className="flex items-center gap-2 text-sm text-slate-200">
            <input
              type="checkbox"
              disabled={!isAdmin}
              checked={cfg.enable_reranking}
              onChange={(e) => setCfg({ ...cfg, enable_reranking: e.target.checked })}
              className="accent-violet-500"
            />
            Enable Reranking
          </label>
        </div>

        {error && <div className="text-xs text-rose-400">{error}</div>}
        {saved && (
          <div className="flex items-center gap-1.5 text-xs text-emerald-400">
            <CheckCircle2 className="w-4 h-4" /> Runtime configuration updated.
          </div>
        )}

        <div className="flex items-center justify-between pt-3 border-t border-slate-800/80">
          <span className="text-xs text-slate-500">
            API keys are managed securely via backend environment variables (.env).
          </span>
          {isAdmin ? (
            <button type="submit" className="btn-primary">
              <Save className="w-4 h-4" /> Save Configuration
            </button>
          ) : (
            <span className="text-xs text-amber-400">Admin role required to modify settings.</span>
          )}
        </div>
      </form>
    </div>
  );
}
