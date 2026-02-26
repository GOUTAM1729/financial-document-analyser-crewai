"""
PDF text extraction and chunking utilities.

Fixes from original tools.py:
- Replaced undefined `Pdf` class with `pypdf.PdfReader`
- Made functions synchronous (CrewAI tools expect sync)
- Added chunking for large documents
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import List

from pypdf import PdfReader


def extract_text(path: str | Path) -> str:
    """Extract all text from a PDF file using pypdf.

    Args:
        path: Path to the PDF file.

    Returns:
        Concatenated text from all pages, separated by page markers.
    """
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"PDF not found: {path}")

    reader = PdfReader(str(path))
    pages: list[str] = []
    for i, page in enumerate(reader.pages, start=1):
        text = page.extract_text() or ""
        # Collapse excessive blank lines
        while "\n\n\n" in text:
            text = text.replace("\n\n\n", "\n\n")
        pages.append(f"[Page {i}]\n{text.strip()}")

    return "\n\n".join(pages)


def chunk_text(
    text: str,
    chunk_size: int = 4000,
    overlap: int = 200,
) -> List[str]:
    """Split text into overlapping chunks for LLM context windows.

    Args:
        text: Full document text.
        chunk_size: Max characters per chunk.
        overlap: Overlap between consecutive chunks.

    Returns:
        List of text chunks.
    """
    if len(text) <= chunk_size:
        return [text]

    chunks: list[str] = []
    start = 0
    while start < len(text):
        end = start + chunk_size
        chunks.append(text[start:end])
        start = end - overlap
    return chunks


def file_hash(path: str | Path) -> str:
    """Return SHA-256 hex digest for a file."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(8192), b""):
            h.update(block)
    return h.hexdigest()
