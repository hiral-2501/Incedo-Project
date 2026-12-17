import React, { useEffect, useState } from 'react';
import { Database, Search, Trash2, FileText, RefreshCw } from 'lucide-react';
import { api } from '../services/api';

export default function RepositoryPage() {
  const [docs, setDocs] = useState([]);
  const [stats, setStats] = useState(null);
  const [fileTypeFilter, setFileTypeFilter] = useState('');
  const [collectionFilter, setCollectionFilter] = useState('');
  const [searchQuery, setSearchQuery] = useState('');
  const [searchHits, setSearchHits] = useState(null);
  const [loading, setLoading] = useState(true);

  const loadRepo = async () => {
    setLoading(true);
    try {
      const [d, s] = await Promise.all([
        api.listDocuments({
          fileType: fileTypeFilter || undefined,
          collection: collectionFilter || undefined,
        }),
        api.knowledgeStats(),
      ]);
      setDocs(d.documents || []);
      setStats(s);
    } catch (e) {
      console.error(e);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadRepo();
  }, [fileTypeFilter, collectionFilter]);

  const handleSearch = async (e) => {
    e.preventDefault();
    if (!searchQuery.trim()) {
      setSearchHits(null);
      return;
    }
    try {
      const res = await api.searchKnowledge(searchQuery, 6, collectionFilter || null);
      setSearchHits(res);
    } catch (err) {
      alert(err.message);
    }
  };

  const handleDelete = async (docId, filename) => {
    if (!window.confirm(`Delete '${filename}' and all its indexed vectors?`)) return;
    try {
      await api.deleteDocument(docId);
      await loadRepo();
    } catch (err) {
      alert(err.message);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold text-white tracking-tight">Knowledge Repository</h1>
          <p className="text-sm text-slate-400 mt-1">
            Persistent ChromaDB vector store with hybrid semantic + BM25 search and document lifecycle controls.
          </p>
        </div>
        <button onClick={loadRepo} className="btn-secondary">
          <RefreshCw className="w-4 h-4" />
          Refresh
        </button>
      </div>

      {/* Repository Metadata Banner */}
      {stats && (
        <div className="enterprise-card p-4 grid grid-cols-2 md:grid-cols-4 gap-4 text-xs">
          <div>
            <span className="text-slate-400 block">Total Documents</span>
            <span className="text-lg font-semibold text-white">{stats.total_documents}</span>
          </div>
          <div>
            <span className="text-slate-400 block">Indexed Chunks</span>
            <span className="text-lg font-semibold text-white">{stats.total_chunks}</span>
          </div>
          <div>
            <span className="text-slate-400 block">Embedding Model</span>
            <span className="text-sm font-mono text-blue-400">{stats.embedding_model}</span>
          </div>
          <div>
            <span className="text-slate-400 block">Vector Database</span>
            <span className="text-sm font-medium text-emerald-400">{stats.vector_db}</span>
          </div>
        </div>
      )}

      {/* Semantic + BM25 Search */}
      <div className="enterprise-card p-5 space-y-4">
        <form onSubmit={handleSearch} className="flex flex-wrap gap-3">
          <div className="flex-1 min-w-[240px] relative">
            <Search className="w-4 h-4 text-slate-500 absolute left-3 top-2.5" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search indexed knowledge chunks (hybrid vector + BM25)..."
              className="enterprise-input w-full pl-9"
            />
          </div>
          <button type="submit" className="btn-primary">
            Search Knowledge
          </button>
          {searchHits && (
            <button
              type="button"
              onClick={() => {
                setSearchHits(null);
                setSearchQuery('');
              }}
              className="btn-secondary"
            >
              Clear
            </button>
          )}
        </form>

        {searchHits && (
          <div className="space-y-2.5 pt-2 border-t border-slate-800/80">
            <div className="text-xs text-slate-400">
              Found {searchHits.results.length} chunks in {searchHits.latency_ms} ms
            </div>
            {searchHits.results.map((hit) => (
              <div key={hit.chunk_id} className="p-3.5 rounded-lg bg-[#090D16] border border-slate-800 space-y-1.5">
                <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                  <span className="font-medium text-blue-400">
                    {hit.filename} {hit.page_number ? `(p.${hit.page_number})` : ''}
                  </span>
                  <div className="flex items-center gap-3 font-mono text-[11px] text-slate-400">
                    <span>Score: {(hit.score * 100).toFixed(1)}%</span>
                    {hit.vector_score != null && <span>Vec: {hit.vector_score.toFixed(2)}</span>}
                    {hit.bm25_score != null && <span>BM25: {hit.bm25_score.toFixed(2)}</span>}
                  </div>
                </div>
                <p className="text-xs text-slate-300 leading-relaxed">{hit.content}</p>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Filters & Documents Table */}
      <div className="enterprise-card overflow-hidden">
        <div className="p-4 border-b border-slate-800/80 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2 text-sm font-semibold text-white">
            <Database className="w-4 h-4 text-blue-400" />
            Indexed Documents ({docs.length})
          </div>
          <div className="flex items-center gap-2.5">
            <select
              value={fileTypeFilter}
              onChange={(e) => setFileTypeFilter(e.target.value)}
              className="enterprise-input text-xs py-1.5"
            >
              <option value="">All Types</option>
              <option value="pdf">PDF</option>
              <option value="docx">DOCX</option>
              <option value="md">Markdown</option>
              <option value="txt">TXT</option>
              <option value="csv">CSV</option>
              <option value="json">JSON</option>
              <option value="xlsx">XLSX</option>
            </select>
            <select
              value={collectionFilter}
              onChange={(e) => setCollectionFilter(e.target.value)}
              className="enterprise-input text-xs py-1.5"
            >
              <option value="">All Collections</option>
              {(stats?.collections || []).map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-[#090D16] text-slate-400 uppercase tracking-wider border-b border-slate-800">
              <tr>
                <th className="px-4 py-3">Document</th>
                <th className="px-4 py-3">Type</th>
                <th className="px-4 py-3">Collection</th>
                <th className="px-4 py-3">Chunks</th>
                <th className="px-4 py-3">Size</th>
                <th className="px-4 py-3">Uploaded</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {loading ? (
                <tr>
                  <td colSpan={8} className="px-4 py-8 text-center text-slate-500">
                    Loading documents...
                  </td>
                </tr>
              ) : docs.length === 0 ? (
                <tr>
                  <td colSpan={8} className="px-4 py-8 text-center text-slate-500">
                    No documents indexed yet.
                  </td>
                </tr>
              ) : (
                docs.map((doc) => (
                  <tr key={doc.document_id} className="hover:bg-slate-800/30 transition-colors">
                    <td className="px-4 py-3 font-medium text-slate-200 flex items-center gap-2">
                      <FileText className="w-4 h-4 text-blue-400 shrink-0" />
                      <span>{doc.filename}</span>
                    </td>
                    <td className="px-4 py-3 uppercase font-mono text-slate-400">{doc.file_type}</td>
                    <td className="px-4 py-3">
                      <span className="px-2 py-0.5 rounded bg-slate-800 text-slate-300">{doc.collection}</span>
                    </td>
                    <td className="px-4 py-3 font-mono text-slate-300">{doc.chunk_count}</td>
                    <td className="px-4 py-3 font-mono text-slate-400">
                      {(doc.size_bytes / 1024).toFixed(1)} KB
                    </td>
                    <td className="px-4 py-3 text-slate-400">
                      {new Date(doc.upload_timestamp).toLocaleString()}
                    </td>
                    <td className="px-4 py-3">
                      <span className="px-2 py-0.5 rounded bg-emerald-500/15 text-emerald-400 font-medium">
                        {doc.status}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-right">
                      <button
                        onClick={() => handleDelete(doc.document_id, doc.filename)}
                        className="p-1.5 rounded hover:bg-rose-500/15 text-slate-400 hover:text-rose-400 transition-colors"
                        title="Delete document and vectors"
                      >
                        <Trash2 className="w-4 h-4" />
                      </button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
