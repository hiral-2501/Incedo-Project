"""Multi-format document extractors for PDF, DOCX, TXT, MD, CSV, JSON, and XLSX."""

import csv
import io
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

import openpyxl
import pandas as pd
from docx import Document as DocxDocument
from pypdf import PdfReader


SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".txt", ".md", ".csv", ".json", ".xlsx"}


@dataclass
class ExtractedSegment:
    """Represents a logical unit of extracted content (e.g., a PDF page or table block)."""

    text: str
    page_number: Optional[int] = None
    metadata: Dict[str, Any] = field(default_factory=dict)


def normalize_text(text: str) -> str:
    """Clean and normalize extracted text while preserving paragraph structure."""
    if not text:
        return ""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    lines = [line.strip() for line in text.split("\n")]
    return "\n".join(lines).strip()


def _extract_pdf(file_bytes: bytes, filename: str) -> List[ExtractedSegment]:
    reader = PdfReader(io.BytesIO(file_bytes))
    segments: List[ExtractedSegment] = []
    for idx, page in enumerate(reader.pages, start=1):
        raw = page.extract_text() or ""
        cleaned = normalize_text(raw)
        if cleaned:
            segments.append(
                ExtractedSegment(
                    text=cleaned,
                    page_number=idx,
                    metadata={"source_format": "pdf", "total_pages": len(reader.pages)},
                )
            )
    return segments


def _extract_docx(file_bytes: bytes, filename: str) -> List[ExtractedSegment]:
    doc = DocxDocument(io.BytesIO(file_bytes))
    parts: List[str] = []
    for para in doc.paragraphs:
        if para.text and para.text.strip():
            parts.append(para.text.strip())
    for t_idx, table in enumerate(doc.tables, start=1):
        headers = [cell.text.strip() for cell in table.rows[0].cells] if table.rows else []
        for r_idx, row in enumerate(table.rows[1:], start=1):
            vals = [cell.text.strip() for cell in row.cells]
            if any(vals):
                row_pairs = [
                    f"{headers[i] if i < len(headers) and headers[i] else f'Col{i+1}'}: {val}"
                    for i, val in enumerate(vals)
                    if val
                ]
                parts.append(f"[Table {t_idx} Row {r_idx}] " + " | ".join(row_pairs))
    combined = normalize_text("\n\n".join(parts))
    return [ExtractedSegment(text=combined, page_number=1, metadata={"source_format": "docx"})] if combined else []


def _extract_text_or_md(file_bytes: bytes, ext: str) -> List[ExtractedSegment]:
    decoded = file_bytes.decode("utf-8", errors="replace")
    cleaned = normalize_text(decoded)
    return (
        [ExtractedSegment(text=cleaned, page_number=1, metadata={"source_format": ext.lstrip(".")})]
        if cleaned
        else []
    )


def _dataframe_to_segments(df: pd.DataFrame, source_format: str, sheet_name: Optional[str] = None) -> List[ExtractedSegment]:
    if df.empty:
        return []
    df = df.fillna("")
    columns = [str(c).strip() for c in df.columns]
    row_lines: List[str] = []
    for idx, row in df.iterrows():
        pairs = []
        for col in columns:
            val = str(row[col]).strip()
            if val:
                pairs.append(f"{col}: {val}")
        if pairs:
            prefix = f"[Sheet: {sheet_name} | Row {idx + 1}]" if sheet_name else f"[Row {idx + 1}]"
            row_lines.append(f"{prefix} " + " | ".join(pairs))

    # Group rows into blocks of ~25 rows so chunking remains coherent
    segments: List[ExtractedSegment] = []
    batch_size = 25
    for start in range(0, len(row_lines), batch_size):
        block = "\n".join(row_lines[start : start + batch_size])
        segments.append(
            ExtractedSegment(
                text=block,
                page_number=(start // batch_size) + 1,
                metadata={
                    "source_format": source_format,
                    "sheet_name": sheet_name or "default",
                    "columns": ", ".join(columns),
                    "row_range": f"{start + 1}-{min(start + batch_size, len(row_lines))}",
                },
            )
        )
    return segments


def _extract_csv(file_bytes: bytes) -> List[ExtractedSegment]:
    df = pd.read_csv(io.BytesIO(file_bytes))
    return _dataframe_to_segments(df, "csv")


def _extract_xlsx(file_bytes: bytes) -> List[ExtractedSegment]:
    excel = pd.ExcelFile(io.BytesIO(file_bytes), engine="openpyxl")
    all_segments: List[ExtractedSegment] = []
    for sheet in excel.sheet_names:
        df = excel.parse(sheet_name=sheet)
        all_segments.extend(_dataframe_to_segments(df, "xlsx", sheet_name=sheet))
    return all_segments


def _flatten_json(obj: Any, prefix: str = "") -> List[str]:
    lines: List[str] = []
    if isinstance(obj, dict):
        parts = []
        nested = []
        for k, v in obj.items():
            key_path = f"{prefix}.{k}" if prefix else str(k)
            if isinstance(v, (dict, list)):
                nested.extend(_flatten_json(v, key_path))
            else:
                parts.append(f"{key_path}: {v}")
        if parts:
            lines.append(" | ".join(parts))
        lines.extend(nested)
    elif isinstance(obj, list):
        for idx, item in enumerate(obj):
            item_prefix = f"{prefix}[{idx}]" if prefix else f"Record[{idx}]"
            lines.extend(_flatten_json(item, item_prefix))
    else:
        lines.append(f"{prefix}: {obj}" if prefix else str(obj))
    return lines


def _extract_json(file_bytes: bytes) -> List[ExtractedSegment]:
    data = json.loads(file_bytes.decode("utf-8", errors="replace"))
    lines = _flatten_json(data)
    text = normalize_text("\n".join(lines))
    return [ExtractedSegment(text=text, page_number=1, metadata={"source_format": "json"})] if text else []


def extract_segments(file_bytes: bytes, filename: str) -> List[ExtractedSegment]:
    """Extract normalized text segments with metadata from supported file types."""
    ext = Path(filename).suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError(f"Unsupported file extension '{ext}'. Supported: {', '.join(sorted(SUPPORTED_EXTENSIONS))}")

    if ext == ".pdf":
        return _extract_pdf(file_bytes, filename)
    if ext == ".docx":
        return _extract_docx(file_bytes, filename)
    if ext in {".txt", ".md"}:
        return _extract_text_or_md(file_bytes, ext)
    if ext == ".csv":
        return _extract_csv(file_bytes)
    if ext == ".xlsx":
        return _extract_xlsx(file_bytes)
    if ext == ".json":
        return _extract_json(file_bytes)
    raise ValueError(f"Unhandled file extension: {ext}")
