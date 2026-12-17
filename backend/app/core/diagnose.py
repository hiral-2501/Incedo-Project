"""Standalone self-diagnosis CLI for the Incedo Enterprise GenAI Knowledge Assistant.

Run from project root:
    $env:PYTHONPATH = "backend"
    backend\\.venv\\Scripts\\python.exe -m app.core.diagnose
"""

import importlib
import sys
from pathlib import Path

from app.core.config import ROOT_DIR, settings
from app.embeddings.provider import embedding_provider
from app.rag.llm_provider import llm_provider
from app.vectorstore.chroma_store import vector_store


REQUIRED_PACKAGES = [
    "fastapi",
    "uvicorn",
    "pydantic",
    "pydantic_settings",
    "chromadb",
    "langchain_core",
    "langchain_text_splitters",
    "rank_bm25",
    "sentence_transformers",
    "pypdf",
    "docx",
    "pandas",
    "openpyxl",
    "jwt",
    "httpx",
]


def run_diagnostics() -> int:
    failures = 0
    warnings = 0

    def ok(label: str, detail: str):
        print(f"  [PASS] {label}: {detail}")

    def warn(label: str, detail: str):
        nonlocal warnings
        warnings += 1
        print(f"  [WARN] {label}: {detail}")

    def fail(label: str, detail: str):
        nonlocal failures
        failures += 1
        print(f"  [FAIL] {label}: {detail}")

    print("=" * 72)
    print("INCEDO ENTERPRISE GENAI KNOWLEDGE ASSISTANT - DIAGNOSTIC REPORT")
    print("=" * 72)

    # 1. Python & Environment
    print("\n1. Python Runtime & Dependencies")
    py_ver = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
    if sys.version_info >= (3, 11):
        ok("Python Version", py_ver)
    else:
        warn("Python Version", f"{py_ver} (3.11+ recommended)")

    missing_pkgs = []
    for pkg in REQUIRED_PACKAGES:
        try:
            importlib.import_module(pkg)
        except ImportError:
            missing_pkgs.append(pkg)
    if not missing_pkgs:
        ok("Dependencies", f"All {len(REQUIRED_PACKAGES)} required packages installed")
    else:
        fail("Dependencies", f"Missing packages: {', '.join(missing_pkgs)}")

    # 2. Configuration & Secrets
    print("\n2. Environment & Configuration")
    env_file = ROOT_DIR / ".env"
    if env_file.exists():
        ok(".env File", str(env_file))
    else:
        warn(".env File", "Missing .env file (using defaults/environment)")

    if len(settings.JWT_SECRET.encode("utf-8")) >= 32:
        ok("JWT_SECRET", "Length >= 32 bytes (RFC 7518 compliant)")
    else:
        warn("JWT_SECRET", "Shorter than 32 bytes; update in .env")

    if settings.LLM_PROVIDER == "groq" and not settings.GROQ_API_KEY:
        warn("LLM Config", "LLM_PROVIDER=groq but GROQ_API_KEY is empty (fallback mode active)")
    elif settings.LLM_PROVIDER == "openai" and not settings.OPENAI_API_KEY:
        warn("LLM Config", "LLM_PROVIDER=openai but OPENAI_API_KEY is empty (fallback mode active)")
    else:
        ok("LLM Config", f"Provider={llm_provider.active_provider}, Model={llm_provider.active_model}")

    ok("Embedding Config", f"Provider={embedding_provider.active_provider}, Model={embedding_provider.active_model_name}")

    # 3. Storage & Permissions
    print("\n3. Storage Directories & Permissions")
    for name, path in [
        ("UPLOADS_DIR", settings.UPLOADS_DIR),
        ("PROCESSED_DIR", settings.PROCESSED_DIR),
        ("CHROMA_DIR", settings.CHROMA_DIR),
        ("EVALUATION_DIR", settings.EVALUATION_DIR),
    ]:
        try:
            path.mkdir(parents=True, exist_ok=True)
            probe = path / ".write_probe"
            probe.write_text("ok", encoding="utf-8")
            probe.unlink()
            ok(name, f"Writable ({path})")
        except Exception as exc:
            fail(name, f"Not writable ({path}): {exc}")

    # 4. Vector Database & Persistence
    print("\n4. Vector Database & Persistence")
    vdb_status = vector_store.health_check()
    docs = vector_store.list_documents()
    chunks = vector_store.total_chunks()
    if vdb_status == "healthy":
        ok("ChromaDB", f"Healthy | Documents={len(docs)} | Indexed Chunks={chunks}")
    else:
        fail("ChromaDB", f"Status={vdb_status}")

    # 5. Frontend Build
    print("\n5. Frontend Build")
    dist_index = ROOT_DIR / "frontend" / "dist" / "index.html"
    if dist_index.exists():
        ok("Frontend Production Build", f"Found {dist_index}")
    else:
        warn("Frontend Production Build", "frontend/dist/index.html not built (run: npm --prefix frontend run build)")

    print("\n" + "=" * 72)
    print(f"SUMMARY: {failures} failure(s), {warnings} warning(s)")
    print("=" * 72)
    return 1 if failures > 0 else 0


if __name__ == "__main__":
    sys.exit(run_diagnostics())
