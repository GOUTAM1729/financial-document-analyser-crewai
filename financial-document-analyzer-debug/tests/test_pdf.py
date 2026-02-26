"""
Unit tests for PDF extraction utilities.
"""

import os
import pytest
from app.pdf import extract_text, chunk_text, file_hash


# Path to the sample PDF included in the repo
SAMPLE_PDF = os.path.join(os.path.dirname(__file__), "..", "data", "TSLA-Q2-2025-Update.pdf")


class TestExtractText:
    """Tests for the extract_text function."""

    def test_extracts_non_empty_text(self):
        """The sample TSLA PDF should yield meaningful text."""
        text = extract_text(SAMPLE_PDF)
        assert isinstance(text, str)
        assert len(text) > 100, "Extracted text is suspiciously short"

    def test_contains_tesla_reference(self):
        """The Tesla PDF should mention 'Tesla' somewhere."""
        text = extract_text(SAMPLE_PDF)
        assert "Tesla" in text or "TSLA" in text, "Expected 'Tesla' or 'TSLA' in extracted text"

    def test_contains_page_markers(self):
        """Extracted text should contain [Page N] markers."""
        text = extract_text(SAMPLE_PDF)
        assert "[Page 1]" in text

    def test_file_not_found(self):
        """Should raise FileNotFoundError for a missing file."""
        with pytest.raises(FileNotFoundError):
            extract_text("nonexistent.pdf")


class TestChunkText:
    """Tests for the chunk_text function."""

    def test_short_text_single_chunk(self):
        """Text shorter than chunk_size should return a single chunk."""
        text = "Short text"
        chunks = chunk_text(text, chunk_size=100)
        assert len(chunks) == 1
        assert chunks[0] == text

    def test_long_text_multiple_chunks(self):
        """Long text should be split into overlapping chunks."""
        text = "A" * 10000
        chunks = chunk_text(text, chunk_size=4000, overlap=200)
        assert len(chunks) > 1
        # Each chunk (except possibly the last) should be chunk_size long
        assert len(chunks[0]) == 4000

    def test_overlap_is_present(self):
        """Consecutive chunks should share overlapping content."""
        text = "".join(str(i % 10) for i in range(10000))
        chunks = chunk_text(text, chunk_size=1000, overlap=100)
        # The end of chunk 0 should match the beginning of chunk 1
        assert chunks[0][-100:] == chunks[1][:100]


class TestFileHash:
    """Tests for the file_hash function."""

    def test_returns_hex_string(self):
        """Hash should be a 64-char hex string (SHA-256)."""
        h = file_hash(SAMPLE_PDF)
        assert isinstance(h, str)
        assert len(h) == 64
        assert all(c in "0123456789abcdef" for c in h)

    def test_consistent_hash(self):
        """Same file should always produce the same hash."""
        h1 = file_hash(SAMPLE_PDF)
        h2 = file_hash(SAMPLE_PDF)
        assert h1 == h2
