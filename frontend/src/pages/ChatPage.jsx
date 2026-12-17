import React, { useEffect, useRef, useState } from 'react';
import {
  Send,
  Trash2,
  FileText,
  ShieldAlert,
  CheckCircle2,
  Sparkles,
  BookOpen,
} from 'lucide-react';
import { api } from '../services/api';

export default function ChatPage() {
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState('');
  const [collection, setCollection] = useState('all');
  const [collections, setCollections] = useState(['default']);
  const [topK, setTopK] = useState(5);
  const [useHybrid, setUseHybrid] = useState(true);
  const [loading, setLoading] = useState(false);
  const [selectedCitations, setSelectedCitations] = useState([]);
  const bottomRef = useRef(null);

  useEffect(() => {
    Promise.all([api.chatHistory('default-session'), api.knowledgeStats()])
      .then(([hist, stats]) => {
        setMessages(hist || []);
        setCollections(stats.collections || ['default']);
        const lastAssistant = [...(hist || [])].reverse().find((m) => m.role === 'assistant');
        if (lastAssistant?.citations) {
          setSelectedCitations(lastAssistant.citations);
        }
      })
      .catch(console.error);
  }, []);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  const sendQuery = async (text) => {
    const q = (text ?? input).trim();
    if (!q || loading) return;

    const userMsg = {
      id: `local_${Date.now()}`,
      role: 'user',
      content: q,
      timestamp: new Date().toISOString(),
    };
    setMessages((prev) => [...prev, userMsg]);
    if (!text) setInput('');
    setLoading(true);

    try {
      const resp = await api.chat({
        query: q,
        session_id: 'default-session',
        collection: collection === 'all' ? null : collection,
        top_k: topK,
        use_hybrid: useHybrid,
      });

      const assistantMsg = {
        id: resp.query_id,
        role: 'assistant',
        content: resp.answer,
        citations: resp.citations || [],
        follow_up_questions: resp.follow_up_questions || [],
        grounded: resp.grounded,
        guardrail_status: resp.guardrail_status,
        model_used: resp.model_used,
        latency_ms: resp.total_latency_ms,
        timestamp: resp.timestamp,
      };
      setMessages((prev) => [...prev, assistantMsg]);
      setSelectedCitations(resp.citations || []);
    } catch (err) {
      setMessages((prev) => [
        ...prev,
        {
          id: `err_${Date.now()}`,
          role: 'assistant',
          content: `Error: ${err.message}`,
          grounded: false,
          citations: [],
          timestamp: new Date().toISOString(),
        },
      ]);
    } finally {
      setLoading(false);
    }
  };

  const handleClear = async () => {
    await api.clearChatHistory('default-session');
    setMessages([]);
    setSelectedCitations([]);
  };

  return (
    <div className="h-[calc(100vh-4rem)] flex flex-col gap-4">
      {/* Header & Controls */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold text-white tracking-tight">AI Knowledge Assistant</h1>
          <p className="text-xs text-slate-400">
            Grounded enterprise RAG with hybrid retrieval, guardrails, and verifiable source citations.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2.5">
          <select
            value={collection}
            onChange={(e) => setCollection(e.target.value)}
            className="enterprise-input text-xs py-1.5"
          >
            <option value="all">All Collections</option>
            {collections.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>
          <label className="flex items-center gap-1.5 text-xs text-slate-300 bg-[#0F1624] border border-slate-800 px-2.5 py-1.5 rounded-lg">
            <input
              type="checkbox"
              checked={useHybrid}
              onChange={(e) => setUseHybrid(e.target.checked)}
              className="accent-blue-500"
            />
            Hybrid (Vec+BM25)
          </label>
          <button onClick={handleClear} className="btn-secondary text-xs py-1.5">
            <Trash2 className="w-3.5 h-3.5" />
            Clear Chat
          </button>
        </div>
      </div>

      {/* Main Split: Chat + Citations Inspector */}
      <div className="flex-1 min-h-0 grid grid-cols-1 lg:grid-cols-3 gap-5">
        {/* Chat Thread */}
        <div className="lg:col-span-2 enterprise-card flex flex-col min-h-0">
          <div className="flex-1 overflow-y-auto p-5 space-y-4">
            {messages.length === 0 ? (
              <div className="h-full flex flex-col items-center justify-center text-center max-w-md mx-auto space-y-4">
                <div className="w-12 h-12 rounded-xl bg-blue-500/10 border border-blue-500/20 flex items-center justify-center">
                  <Sparkles className="w-6 h-6 text-blue-400" />
                </div>
                <div>
                  <h3 className="text-sm font-semibold text-white">Ask your enterprise knowledge base</h3>
                  <p className="text-xs text-slate-400 mt-1">
                    Responses are strictly grounded in uploaded documents with inline [Source N] citations.
                  </p>
                </div>
                <div className="flex flex-wrap justify-center gap-2">
                  {[
                    'What is the Severity 1 incident SLA?',
                    'What is the minimum unit test coverage required?',
                    'Which Q3 project had the highest RAG accuracy?',
                  ].map((sampleQ) => (
                    <button
                      key={sampleQ}
                      onClick={() => sendQuery(sampleQ)}
                      className="text-xs px-3 py-1.5 rounded-lg bg-slate-800/70 hover:bg-slate-700/80 border border-slate-700 text-slate-200 transition-colors"
                    >
                      {sampleQ}
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              messages.map((msg) => (
                <div
                  key={msg.id}
                  className={`flex flex-col ${msg.role === 'user' ? 'items-end' : 'items-start'}`}
                >
                  <div
                    className={`max-w-[85%] rounded-xl px-4 py-3 text-sm leading-relaxed ${
                      msg.role === 'user'
                        ? 'bg-blue-600 text-white'
                        : 'bg-[#090D16] border border-slate-800 text-slate-200'
                    }`}
                  >
                    <div className="whitespace-pre-wrap">{msg.content}</div>

                    {msg.role === 'assistant' && (
                      <div className="mt-3 pt-2.5 border-t border-slate-800/80 flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-400">
                        <div className="flex items-center gap-2">
                          {msg.guardrail_status === 'blocked' ? (
                            <span className="inline-flex items-center gap-1 text-rose-400">
                              <ShieldAlert className="w-3.5 h-3.5" /> Guardrail Blocked
                            </span>
                          ) : msg.grounded ? (
                            <span className="inline-flex items-center gap-1 text-emerald-400">
                              <CheckCircle2 className="w-3.5 h-3.5" /> Grounded
                            </span>
                          ) : (
                            <span className="text-amber-400">Insufficient Context</span>
                          )}
                          {msg.model_used && <span className="font-mono">• {msg.model_used}</span>}
                          {msg.latency_ms != null && <span className="font-mono">• {msg.latency_ms}ms</span>}
                        </div>

                        {msg.citations?.length > 0 && (
                          <button
                            onClick={() => setSelectedCitations(msg.citations)}
                            className="text-blue-400 hover:underline font-medium"
                          >
                            View {msg.citations.length} Sources →
                          </button>
                        )}
                      </div>
                    )}
                  </div>

                  {msg.role === 'assistant' && msg.follow_up_questions?.length > 0 && (
                    <div className="mt-2 flex flex-wrap gap-1.5 max-w-[85%]">
                      {msg.follow_up_questions.map((fq, idx) => (
                        <button
                          key={idx}
                          onClick={() => sendQuery(fq)}
                          className="text-[11px] px-2.5 py-1 rounded-md bg-slate-900 hover:bg-slate-800 border border-slate-800 text-slate-300 transition-colors"
                        >
                          {fq}
                        </button>
                      ))}
                    </div>
                  )}
                </div>
              ))
            )}
            {loading && (
              <div className="text-xs text-slate-400 animate-pulse">
                Retrieving context & generating grounded response...
              </div>
            )}
            <div ref={bottomRef} />
          </div>

          {/* Input Bar */}
          <form
            onSubmit={(e) => {
              e.preventDefault();
              sendQuery();
            }}
            className="p-3.5 border-t border-slate-800/80 flex gap-2.5"
          >
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask a question about your uploaded documents..."
              className="enterprise-input flex-1"
            />
            <button type="submit" disabled={loading || !input.trim()} className="btn-primary">
              <Send className="w-4 h-4" />
              Send
            </button>
          </form>
        </div>

        {/* Source Citations Panel */}
        <div className="enterprise-card flex flex-col min-h-0">
          <div className="p-4 border-b border-slate-800/80 flex items-center gap-2 text-sm font-semibold text-white">
            <BookOpen className="w-4 h-4 text-violet-400" />
            Source Citations ({selectedCitations.length})
          </div>
          <div className="flex-1 overflow-y-auto p-4 space-y-3">
            {selectedCitations.length === 0 ? (
              <div className="text-xs text-slate-500 text-center py-10">
                Source excerpts, page numbers, and relevance scores for the selected answer will appear here.
              </div>
            ) : (
              selectedCitations.map((cit, idx) => (
                <div
                  key={cit.chunk_id}
                  className="p-3 rounded-lg bg-[#090D16] border border-slate-800 space-y-1.5"
                >
                  <div className="flex items-center justify-between gap-2 text-xs">
                    <span className="font-semibold text-blue-400 flex items-center gap-1.5 truncate">
                      <FileText className="w-3.5 h-3.5 shrink-0" />
                      [Source {idx + 1}] {cit.filename}
                    </span>
                    <span className="px-1.5 py-0.5 rounded bg-blue-500/15 text-blue-300 font-mono text-[10px]">
                      {(cit.relevance_score * 100).toFixed(0)}%
                    </span>
                  </div>
                  <div className="text-[11px] text-slate-500 font-mono">
                    Collection: {cit.collection} {cit.page_number ? `• Page ${cit.page_number}` : ''}
                  </div>
                  <p className="text-xs text-slate-300 leading-relaxed">{cit.excerpt}</p>
                </div>
              ))
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
