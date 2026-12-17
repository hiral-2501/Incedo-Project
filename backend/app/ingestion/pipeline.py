"""End-to-end document ingestion pipeline with validation, deduplication, and persistence."""

import hashlib
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from app.core.config import settings
from app.core.logging_config import logger
from app.embeddings.provider import embedding_provider
from app.ingestion.chunker import chunk_segments
from app.ingestion.extractors import SUPPORTED_EXTENSIONS, extract_segments
from app.monitoring.tracker import monitoring_tracker
from app.schemas.documents import DocumentRecord
from app.vectorstore.chroma_store import vector_store


def ingest_file(
    file_bytes: bytes,
    filename: str,
    collection: str = "default",
    chunk_size: Optional[int] = None,
    chunk_overlap: Optional[int] = None,
) -> DocumentRecord:
    """Validate, extract, chunk, embed, and store a document in ChromaDB."""
    # Sanitize filename against path traversal, control chars, null bytes
    cleaned_name = re.sub(r"[^\w\s\.\-]", "_", Path(filename).name).strip()
    safe_name = cleaned_name or f"unnamed_{uuid.uuid4().hex[:6]}"
    ext = Path(safe_name).suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError(
            f"Unsupported file type '{ext}'. Allowed: {', '.join(sorted(SUPPORTED_EXTENSIONS))}"
        )

    # Magic byte verification to prevent disguised malicious executables
    if ext == ".pdf" and not file_bytes.startswith(b"%PDF"):
        raise ValueError(f"File '{safe_name}' does not have a valid PDF header signature.")
    if ext in {".docx", ".xlsx"} and not file_bytes.startswith(b"PK\x03\x04"):
        raise ValueError(f"File '{safe_name}' is not a valid OpenXML/ZIP archive.")
    if ext in {".txt", ".md", ".csv", ".json"} and b"\x00" in file_bytes[:1024]:
        raise ValueError(f"File '{safe_name}' contains binary null bytes and cannot be ingested as text.")

    max_bytes = settings.MAX_FILE_SIZE_MB * 1024 * 1024
    if len(file_bytes) == 0:
        raise ValueError(f"File '{safe_name}' is empty.")
    if len(file_bytes) > max_bytes:
        raise ValueError(
            f"File '{safe_name}' exceeds maximum size limit of {settings.MAX_FILE_SIZE_MB} MB."
        )

    content_hash = hashlib.sha256(file_bytes).hexdigest()
    existing = vector_store.has_content_hash(content_hash, collection=collection)
    if existing is not None:
        return DocumentRecord(
            document_id=existing.document_id,
            filename=safe_name,
            file_type=ext.lstrip("."),
            size_bytes=len(file_bytes),
            content_hash=content_hash,
            collection=collection,
            upload_timestamp=existing.upload_timestamp,
            status="duplicate",
            chunk_count=existing.chunk_count,
            page_count=existing.page_count,
            chunk_size=existing.chunk_size,
            chunk_overlap=existing.chunk_overlap,
            embedding_model=existing.embedding_model,
        )

    doc_id = f"doc_{uuid.uuid4().hex[:12]}"
    upload_ts = datetime.now(timezone.utc).isoformat()
    effective_chunk_size = chunk_size or settings.DEFAULT_CHUNK_SIZE
    effective_overlap = chunk_overlap if chunk_overlap is not None else settings.DEFAULT_CHUNK_OVERLAP

    # Save raw upload for auditability; clean up on downstream failure to prevent orphan files
    upload_path = settings.UPLOADS_DIR / f"{doc_id}_{safe_name}"
    upload_path.write_bytes(file_bytes)

    try:
        segments = extract_segments(file_bytes, safe_name)
        if not segments:
            raise ValueError(
                f"No readable text content could be extracted from '{safe_name}'. "
                "If this is a scanned image PDF, run OCR before uploading."
            )

        chunks = chunk_segments(
            segments=segments,
            document_id=doc_id,
            filename=safe_name,
            file_type=ext.lstrip("."),
            collection=collection,
            upload_timestamp=upload_ts,
            chunk_size=effective_chunk_size,
            chunk_overlap=effective_overlap,
        )
        if not chunks:
            raise ValueError(f"Chunking produced zero chunks for '{safe_name}'.")

        try:
            embeddings = embedding_provider.embed_texts([c.text for c in chunks])
        except Exception as exc:
            raise RuntimeError(
                f"Embedding generation failed for '{safe_name}'. "
                "Check EMBEDDING_PROVIDER, API key, model availability, and network connectivity."
            ) from exc

        page_numbers = [s.page_number for s in segments if s.page_number is not None]
        page_count = max(page_numbers) if page_numbers else 1

        record = DocumentRecord(
            document_id=doc_id,
            filename=safe_name,
            file_type=ext.lstrip("."),
            size_bytes=len(file_bytes),
            content_hash=content_hash,
            collection=collection,
            upload_timestamp=upload_ts,
            status="indexed",
            chunk_count=len(chunks),
            page_count=page_count,
            chunk_size=effective_chunk_size,
            chunk_overlap=effective_overlap,
            embedding_model=embedding_provider.active_model_name,
            metadata={"stored_path": str(upload_path.name)},
        )

        vector_store.add_document(record=record, chunks=chunks, embeddings=embeddings)
    except Exception as exc:
        if upload_path.exists():
            try:
                upload_path.unlink()
            except OSError:
                pass
        monitoring_tracker.record_ingestion(
            document_id=doc_id,
            filename=safe_name,
            file_type=ext.lstrip("."),
            chunk_count=0,
            status="failed",
        )
        logger.error(
            f"Ingestion failed for '{safe_name}': {exc}",
            extra={"event": "document_ingestion_failed", "metadata": {"document_id": doc_id}},
        )
        raise

    monitoring_tracker.record_ingestion(
        document_id=doc_id,
        filename=safe_name,
        file_type=record.file_type,
        chunk_count=len(chunks),
        status="indexed",
    )
    logger.info(
        f"Ingested document '{safe_name}' ({len(chunks)} chunks)",
        extra={"event": "document_ingested", "metadata": {"document_id": doc_id, "chunks": len(chunks)}},
    )
    return record
