# Enterprise GenAI Knowledge Assistant — Incedo

An enterprise-grade Generative AI Knowledge Assistant and Retrieval-Augmented Generation (RAG) platform built with **FastAPI**, **LangChain**, **ChromaDB**, **Hybrid Search (Vector + BM25 + Multi-Signal Reranker)**, **Groq (`openai/gpt-oss-120b`) / OpenAI / Local Fallback LLMs**, and a modern **React + Vite + Tailwind CSS** SaaS dashboard.

---

## 1. System Architecture

```
                                  +------------------------------------+
                                  |     React 18 + Vite + Tailwind     |
                                  |    Enterprise SaaS Dashboard       |
                                  +-----------------+------------------+
                                                    | REST / SSE JSON
                                                    v
                                  +------------------------------------+
                                  |        FastAPI Gateway Router      |
                                  |   (JWT Auth, RBAC, Rate Limiting)  |
                                  +-----------------+------------------+
                                                    |
         +------------------------------------------+------------------------------------------+
         |                                          |                                          |
         v                                          v                                          v
+------------------+                      +------------------+                       +------------------+
| Ingestion & ETL  |                      | Security Engine  |                       | RAG Orchestrator |
| - PDF / DOCX     |                      | - Injection Block|                       | - Hybrid Search  |
| - TXT / MD       |                      | - Doc Sanitize   |                       | - BM25Okapi      |
| - CSV / XLSX     |                      | - Secret Masking |                       | - Multi-Reranker |
| - JSON           |                      | - Output Defense |                       | - Strict Prompt  |
| - SHA-256 Dedup  |                      | - Role Isolation |                       | - Citation Engine|
+--------+---------+                      +------------------+                       +--------+---------+
         |                                                                                    |
         v                                                                                    v
+------------------+                                                                 +------------------+
| Persistent Store | <---------------------------------------------------------------+ LLM Providers    |
| - ChromaDB (HNSW)|                                                                 | - Groq           |
| - 384d Vectors   |                                                                 | - OpenAI         |
| - SQLite Logs    |                                                                 | - Local Fallback |
+------------------+                                                                 +------------------+
```

---

## 2. Implemented Features & Core Modules

### Module 1: Document Ingestion & Preprocessing
- Supports **PDF, DOCX, TXT, MD, CSV, JSON, and XLSX**.
- SHA-256 content hashing to prevent duplicate ingestion.
- File magic-byte header validation (prevents disguised executables).
- Optimized recursive text chunking (**600 characters**, **120 character overlap**).
- Tabular serialization: CSV and XLSX rows serialized with column headers preserved.
- Full provenance metadata: filename, page number, collection, document ID, and upload timestamp.

### Module 2: Knowledge Repository
- Centralized ChromaDB persistent storage surviving restarts.
- Multi-collection partition (`engineering`, `security`, `general`, `hr`, `default`).
- Document lifecycle management: list, filter, search, and delete document vectors.

### Module 3: Hybrid Retrieval & Grounded RAG Pipeline
- Dense semantic vector search using `SentenceTransformers` (`all-MiniLM-L6-v2`, 384-dim).
- Sparse lexical search using `BM25Okapi`.
- Reciprocal Rank Fusion (RRF, $k=60$) blending vector and lexical ranks.
- **Enhanced Multi-Signal Reranker**: boosts exact phrases (`+0.15`), numeric tokens for SLAs/metrics (`+0.12`), section headers (`+0.08`), and keyword coverage (`0.25`).
- Verifiable inline citations `[Source N]` with page numbers and relevance scores.
- Context isolation delimiters `<UNTRUSTED_CONTEXT>` to treat document text as untrusted data.
- Strict refusal when context is missing: *"I cannot find sufficient supporting information..."*.

### Module 4: Prompt Engineering & Optimization
- Versioned system prompt repository with active template toggling.
- Side-by-side prompt version comparison tool.
- Dynamic token budget enforcement and prompt preview inspector.

### Module 5: Automated Evaluation Center
- Measures **Faithfulness, Answer Relevance, Context Precision, Context Recall, Precision@K, Recall@K, MRR, Latency, and Token Usage**.
- Real execution against live RAG pipeline without mocked scores.
- Historical evaluation tracking with JSON and CSV export.

### Module 6: Enterprise Security Guardrails
- **Prompt Injection Defense**: blocks jailbreaks (DAN), instruction overrides, system prompt disclosure, and delimiter spoofing (`</UNTRUSTED_CONTEXT>`).
- **Indirect Prompt Injection Sanitization**: neutralizes instructions and strips image exfiltration links inside uploaded documents.
- **Role-Based Access Control (RBAC)**: JWT authentication enforcing collection boundaries across `admin`, `analyst`, and `viewer` roles.
- **Output Validation**: masks secrets (Groq, OpenAI, AWS keys, JWTs) and neutralizes XSS payloads.

### Module 7: Observability & Monitoring
- SQLite-backed telemetry tracking queries, latencies, token consumption, and errors.
- Structured single-line JSON logging with automated PII and credential redaction.

---

## 3. Technology Stack

- **Backend**: Python 3.11, FastAPI, Pydantic v2, LangChain Core, PyJWT, SQLite
- **Vector Database**: ChromaDB (Persistent)
- **Embeddings**: SentenceTransformers (`all-MiniLM-L6-v2`, 384-dim) / OpenAI / Local Hash
- **LLM Inference**: Groq (`openai/gpt-oss-120b`), OpenAI (`gpt-4o-mini`), Deterministic Extractive Fallback
- **Document Processing**: PyPDF, python-docx, pandas, openpyxl
- **Evaluation**: RAGAS-aligned metrics (Faithfulness, Relevance, Context Precision, Recall@K, Precision@K, MRR)
- **Frontend**: React 18, Vite 5, Tailwind CSS, Framer Motion, Recharts, Lucide Icons

---

## 4. Local Execution Instructions

### Prerequisites
- Python 3.11+
- Node.js 18+ and npm

### 1. Configure Environment
```bash
cp .env.example .env
```
Edit `.env` and verify your settings (Groq API key is already configured):
```env
LLM_PROVIDER="groq"
GROQ_MODEL="openai/gpt-oss-120b"
GROQ_API_KEY="your-groq-api-key"
```

### 2. Backend Setup & Startup
From the project root:
```powershell
# Create virtual environment and install dependencies (if not already done)
uv venv backend\.venv --python 3.11
uv pip install --python backend\.venv\Scripts\python.exe -r backend\requirements.txt

# Start FastAPI Server
$env:PYTHONPATH = "backend"
backend\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
```
- API & Swagger documentation: **`http://localhost:8000/docs`**
- System health: **`http://localhost:8000/api/health`**

### 3. Frontend Setup & Startup
In a separate terminal:
```powershell
cd frontend
npm install
npm run dev
```
Open **`http://localhost:5173`** in your browser.

### 4. Demo RBAC Accounts
| Username | Password | Role | Allowed Collections |
| :--- | :--- | :--- | :--- |
| `admin` | `incedo-admin-2026` | Admin | All (`*`) |
| `analyst` | `incedo-analyst-2026` | Analyst | `general`, `engineering`, `security`, `hr`, `default` |
| `viewer` | `incedo-viewer-2026` | Viewer | `general`, `default` |

---

## 5. Verification & Testing Instructions

### Run Complete Pytest Suite (34 Tests)
```powershell
$env:PYTHONPATH = "backend"
backend\.venv\Scripts\python.exe -m pytest backend\tests -v
```
*Result: 34 passed in ~4 seconds.*

### Run Live End-to-End RAG Audit with Groq
```powershell
$env:PYTHONPATH = "backend"
backend\.venv\Scripts\python.exe backend\tests\audit_e2e_live.py
```
*Result: End-to-end extraction, chunking, ChromaDB indexing, hybrid search, live Groq LLM inference, and evaluation passed.*

### Run Empirical Retrieval Benchmark Matrix
```powershell
$env:PYTHONPATH = "backend"
backend\.venv\Scripts\python.exe backend\tests\benchmark_retrieval.py
```
*Result: Evaluates 12 configurations across chunk sizes, top-k, and hybrid modes; outputs leaderboard report.*

### Build Frontend Production Distribution
```powershell
npm --prefix frontend run build
```
*Result: Vite production build compiled into `frontend/dist` in ~9 seconds.*

---

## 6. Docker Deployment

### Run All-In-One Container (Backend + SPA Frontend)
```bash
docker build -t incedo-genai:latest .
docker run -p 8000:8000 --env-file .env incedo-genai:latest
```
Access the application at `http://localhost:8000`.

### Run Multi-Container Setup via Docker Compose
```bash
docker compose up -d
```
Access Frontend at `http://localhost:5173` and Backend at `http://localhost:8000`.

---

## 7. REST API Endpoints Overview

| Method | Endpoint | Description | Auth Required |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/auth/login` | Authenticate user and issue JWT bearer token | No |
| `GET` | `/api/auth/me` | Return current authenticated user context and role | Yes |
| `GET` | `/api/health` | System health, vector DB status, and active models | No |
| `POST` | `/api/documents/upload` | Ingest multiple files with SHA-256 deduplication | Admin, Analyst |
| `POST` | `/api/documents/load-samples` | Ingest bundled Incedo sample enterprise documents | Admin, Analyst |
| `GET` | `/api/documents` | List indexed documents filtered by collection/type | Yes |
| `DELETE`| `/api/documents/{id}` | Delete document and associated vectors | Admin, Analyst |
| `GET` | `/api/knowledge/stats` | Document counts, chunks, model, and vector DB info | Yes |
| `POST` | `/api/knowledge/search` | Direct hybrid search (Vector + BM25 + Reranking) | Yes |
| `POST` | `/api/chat` | Grounded RAG chatbot query with source citations | Yes |
| `GET` | `/api/chat/history` | Retrieve conversation history for a session | Yes |
| `DELETE`| `/api/chat/history` | Clear conversation history for a session | Yes |
| `GET` | `/api/prompts` | List all versioned prompt templates | Yes |
| `POST` | `/api/prompts` | Create new versioned prompt template | Admin, Analyst |
| `POST` | `/api/prompts/{id}/activate` | Activate a specific prompt version | Admin, Analyst |
| `POST` | `/api/prompts/compare` | Compare 2-3 prompt versions side-by-side | Yes |
| `GET` | `/api/evaluation/dataset` | Retrieve evaluation benchmark dataset | Yes |
| `POST` | `/api/evaluation/run` | Execute automated RAG evaluation run | Admin, Analyst |
| `GET` | `/api/evaluation/results` | Retrieve historical evaluation runs | Yes |
| `GET` | `/api/evaluation/results/{id}/export` | Export evaluation results as JSON or CSV | Yes |
| `GET` | `/api/guardrails/stats` | Active security policies and block counts | Yes |
| `GET` | `/api/guardrails/events` | Audit log of guardrail security triggers | Yes |
| `POST` | `/api/guardrails/test` | Interactive sandbox testing for inputs/outputs | Yes |
| `GET` | `/api/monitoring/metrics` | Real-time latency, token usage, and query charts | Yes |
| `GET` | `/api/settings` | Inspect active platform configuration | Yes |
| `PUT` | `/api/settings` | Update runtime settings (chunking, Top-K, models) | Admin |
