import React, { useState } from 'react';
import { UploadCloud, FileCheck2, AlertCircle, Sparkles, CheckCircle2 } from 'lucide-react';
import { api } from '../services/api';

const ACCEPTED = '.pdf,.docx,.txt,.md,.csv,.json,.xlsx';

export default function IngestionPage() {
  const [files, setFiles] = useState([]);
  const [collection, setCollection] = useState('default');
  const [chunkSize, setChunkSize] = useState(800);
  const [chunkOverlap, setChunkOverlap] = useState(150);
  const [uploading, setUploading] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState('');

  const handleFileChange = (e) => {
    setFiles(Array.from(e.target.files || []));
    setError('');
  };

  const handleUpload = async () => {
    if (!files.length) return;
    setUploading(true);
    setError('');
    setResult(null);
    try {
      const res = await api.uploadDocuments(files, { collection, chunkSize, chunkOverlap });
      setResult(res);
      setFiles([]);
    } catch (err) {
      setError(err.message);
    } finally {
      setUploading(false);
    }
  };

  const handleLoadSamples = async () => {
    setUploading(true);
    setError('');
    setResult(null);
    try {
      const res = await api.loadSamples();
      setResult(res);
    } catch (err) {
      setError(err.message);
    } finally {
      setUploading(false);
    }
  };

  return (
    <div className="space-y-6 max-w-5xl">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold text-white tracking-tight">Document Ingestion</h1>
          <p className="text-sm text-slate-400 mt-1">
            Extract, normalize, chunk, and embed PDF, DOCX, TXT, MD, CSV, JSON, and XLSX files into ChromaDB.
          </p>
        </div>
        <button onClick={handleLoadSamples} disabled={uploading} className="btn-secondary">
          <Sparkles className="w-4 h-4 text-violet-400" />
          Ingest Sample Enterprise Docs
        </button>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Upload Dropzone */}
        <div className="lg:col-span-2 enterprise-card p-6 space-y-5">
          <label className="flex flex-col items-center justify-center border-2 border-dashed border-slate-700 hover:border-blue-500/60 rounded-xl p-10 cursor-pointer bg-[#090D16]/60 transition-colors">
            <UploadCloud className="w-10 h-10 text-blue-400 mb-3" />
            <span className="text-sm font-medium text-white">Click to select documents</span>
            <span className="text-xs text-slate-400 mt-1">
              Supports PDF, DOCX, TXT, MD, CSV, JSON, XLSX (Max 25 MB per file)
            </span>
            <input type="file" multiple accept={ACCEPTED} onChange={handleFileChange} className="hidden" />
          </label>

          {files.length > 0 && (
            <div className="space-y-2">
              <div className="text-xs font-medium text-slate-300 uppercase tracking-wider">
                Selected Files ({files.length})
              </div>
              <div className="space-y-1.5">
                {files.map((f, idx) => (
                  <div
                    key={idx}
                    className="flex items-center justify-between px-3 py-2 rounded-lg bg-[#090D16] border border-slate-800 text-xs"
                  >
                    <span className="text-slate-200 font-medium truncate">{f.name}</span>
                    <span className="text-slate-400 font-mono">{(f.size / 1024).toFixed(1)} KB</span>
                  </div>
                ))}
              </div>
            </div>
          )}

          {error && (
            <div className="flex items-center gap-2 p-3 rounded-lg bg-rose-500/10 border border-rose-500/30 text-rose-300 text-sm">
              <AlertCircle className="w-4 h-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          <button
            onClick={handleUpload}
            disabled={uploading || files.length === 0}
            className="btn-primary w-full py-2.5"
          >
            {uploading ? 'Processing & Indexing Chunks...' : `Ingest ${files.length || ''} Document(s)`}
          </button>
        </div>

        {/* Chunking & Collection Settings */}
        <div className="enterprise-card p-6 space-y-4">
          <h3 className="text-sm font-semibold text-white">Ingestion Configuration</h3>
          <div>
            <label className="block text-xs text-slate-400 mb-1.5">Target Collection</label>
            <select
              value={collection}
              onChange={(e) => setCollection(e.target.value)}
              className="enterprise-input w-full"
            >
              <option value="default">default</option>
              <option value="engineering">engineering</option>
              <option value="security">security</option>
              <option value="general">general</option>
              <option value="hr">hr</option>
            </select>
          </div>

          <div>
            <label className="block text-xs text-slate-400 mb-1.5">
              Chunk Size (characters): <span className="text-white font-mono">{chunkSize}</span>
            </label>
            <input
              type="range"
              min={200}
              max={2000}
              step={50}
              value={chunkSize}
              onChange={(e) => setChunkSize(Number(e.target.value))}
              className="w-full accent-blue-500"
            />
          </div>

          <div>
            <label className="block text-xs text-slate-400 mb-1.5">
              Chunk Overlap (characters): <span className="text-white font-mono">{chunkOverlap}</span>
            </label>
            <input
              type="range"
              min={0}
              max={500}
              step={25}
              value={chunkOverlap}
              onChange={(e) => setChunkOverlap(Number(e.target.value))}
              className="w-full accent-violet-500"
            />
          </div>

          <div className="p-3 rounded-lg bg-[#090D16] border border-slate-800/80 text-xs text-slate-400 space-y-1">
            <div className="font-medium text-slate-300">Pipeline Guarantees</div>
            <p>• SHA-256 deduplication prevents duplicate indexing.</p>
            <p>• Tabular CSV/XLSX rows are serialized with column headers.</p>
            <p>• Metadata preserved: filename, page, type, collection, timestamp.</p>
          </div>
        </div>
      </div>

      {/* Ingestion Results */}
      {result && (
        <div className="enterprise-card p-6 space-y-4">
          <h3 className="text-sm font-semibold text-white flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4 text-emerald-400" />
            Ingestion Summary
          </h3>
          {result.uploaded?.length > 0 && (
            <div className="space-y-2">
              {result.uploaded.map((doc) => (
                <div
                  key={doc.document_id}
                  className="flex flex-wrap items-center justify-between gap-2 p-3 rounded-lg bg-emerald-500/10 border border-emerald-500/20 text-xs"
                >
                  <div className="flex items-center gap-2">
                    <FileCheck2 className="w-4 h-4 text-emerald-400" />
                    <span className="font-medium text-white">{doc.filename}</span>
                    <span className="text-slate-400">({doc.collection})</span>
                  </div>
                  <div className="flex items-center gap-4 font-mono text-emerald-300">
                    <span>{doc.chunk_count} chunks</span>
                    <span>{doc.embedding_model}</span>
                  </div>
                </div>
              ))}
            </div>
          )}
          {result.duplicates_skipped?.length > 0 && (
            <div className="text-xs text-amber-300 bg-amber-500/10 border border-amber-500/20 rounded-lg p-3">
              Duplicates skipped (already indexed): {result.duplicates_skipped.join(', ')}
            </div>
          )}
          {result.errors?.length > 0 && (
            <div className="text-xs text-rose-300 bg-rose-500/10 border border-rose-500/20 rounded-lg p-3 space-y-1">
              {result.errors.map((e, idx) => (
                <div key={idx}>
                  <strong>{e.filename}:</strong> {e.error}
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
