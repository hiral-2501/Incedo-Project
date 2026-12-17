"""Configurable document chunking with metadata preservation."""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional
from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.ingestion.extractors import ExtractedSegment


@dataclass
class DocumentChunk:
    chunk_id: str
    document_id: str
    text: str
    chunk_index: int
    page_number: Optional[int] = None
    metadata: Dict[str, Any] = field(default_factory=dict)


def chunk_segments(
    segments: List[ExtractedSegment],
    document_id: str,
    filename: str,
    file_type: str,
    collection: str,
    upload_timestamp: str,
    chunk_size: int = 800,
    chunk_overlap: int = 150,
) -> List[DocumentChunk]:
    """Split extracted segments into overlapping chunks with full provenance metadata."""
    effective_overlap = min(chunk_overlap, max(0, chunk_size - 50))
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=effective_overlap,
        separators=["\n\n", "\n", ". ", " ", ""],
    )

    chunks: List[DocumentChunk] = []
    chunk_counter = 0

    for seg in segments:
        if not seg.text.strip():
            continue
        split_texts = splitter.split_text(seg.text)
        for text in split_texts:
            cleaned = text.strip()
            if not cleaned:
                continue
            chunk_id = f"{document_id}_chunk_{chunk_counter:04d}"
            meta: Dict[str, Any] = {
                "document_id": document_id,
                "filename": filename,
                "file_type": file_type,
                "collection": collection,
                "upload_timestamp": upload_timestamp,
                "chunk_index": chunk_counter,
                "page_number": seg.page_number if seg.page_number is not None else 1,
            }
            for k, v in seg.metadata.items():
                if isinstance(v, (str, int, float, bool)):
                    meta[k] = v
            chunks.append(
                DocumentChunk(
                    chunk_id=chunk_id,
                    document_id=document_id,
                    text=cleaned,
                    chunk_index=chunk_counter,
                    page_number=seg.page_number,
                    metadata=meta,
                )
            )
            chunk_counter += 1

    return chunks
