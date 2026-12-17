"""FastAPI application entry point for the Incedo Enterprise GenAI Knowledge Assistant."""

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api import routes_admin, routes_auth, routes_chat, routes_documents
from app.core.config import ROOT_DIR, settings
from app.core.logging_config import logger, setup_logging
from app.monitoring.tracker import monitoring_tracker


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_logging(settings.LOG_LEVEL)
    settings.ensure_directories()
    logger.info(
        f"Starting {settings.APP_NAME}",
        extra={"event": "app_startup", "metadata": {"env": settings.APP_ENV}},
    )
    yield
    logger.info("Shutting down application", extra={"event": "app_shutdown"})


app = FastAPI(
    title=settings.APP_NAME,
    description=(
        "Enterprise-grade Retrieval-Augmented Generation (RAG) Knowledge Platform "
        "with hybrid search, ChromaDB persistence, prompt versioning, automated evaluation, "
        "security guardrails, and observability."
    ),
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    monitoring_tracker.record_api_error(f"Unhandled error on {request.url.path}: {type(exc).__name__}")
    logger.error(f"Unhandled API error: {exc}", extra={"event": "api_error"})
    return JSONResponse(
        status_code=500,
        content={"detail": "An internal server error occurred. Check structured logs for details."},
    )


app.include_router(routes_auth.router)
app.include_router(routes_documents.router)
app.include_router(routes_chat.router)
app.include_router(routes_admin.router)

# Mount frontend production build if available
frontend_dist = ROOT_DIR / "frontend" / "dist"
if frontend_dist.exists() and (frontend_dist / "index.html").exists():
    app.mount("/", StaticFiles(directory=str(frontend_dist), html=True), name="frontend")
