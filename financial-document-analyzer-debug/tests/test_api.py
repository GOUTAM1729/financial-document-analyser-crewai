"""
API integration tests using FastAPI TestClient.

These tests validate endpoint behavior WITHOUT requiring an OpenAI API key
by mocking the CrewAI analysis pipeline.
"""

import os
import json
from unittest.mock import patch, MagicMock

import pytest
from fastapi.testclient import TestClient

# Set a dummy key so config doesn't complain during import
os.environ.setdefault("OPENAI_API_KEY", "sk-test-dummy-key-for-testing")

from app.main import app

SAMPLE_PDF = os.path.join(os.path.dirname(__file__), "..", "data", "TSLA-Q2-2025-Update.pdf")

client = TestClient(app)


class TestHealthEndpoint:
    """Tests for GET /health."""

    def test_health_returns_200(self):
        response = client.get("/health")
        assert response.status_code == 200

    def test_health_response_body(self):
        data = client.get("/health").json()
        assert data["status"] == "healthy"
        assert "version" in data


class TestAnalyzeEndpoint:
    """Tests for POST /v1/analyze."""

    MOCK_RESULT = {
        "company": "Tesla, Inc.",
        "period": "Q2 2025",
        "summary": "Tesla reported strong Q2 results.",
        "key_metrics": {
            "revenue": "$25.5B",
            "gross_margin": "18.2%",
        },
        "risks": ["Competition in EV market"],
        "opportunities": ["Energy storage growth"],
        "recommendations": ["Hold position"],
        "confidence": 0.85,
        "evidence": [
            {"claim": "Revenue was $25.5B", "snippet": "Total revenue of $25.5 billion", "page": 1}
        ],
        "unsupported_claims": [],
    }

    def test_rejects_non_pdf(self):
        """Should return 400 for non-PDF files."""
        response = client.post(
            "/v1/analyze",
            files={"file": ("report.txt", b"not a pdf", "text/plain")},
            data={"query": "test"},
        )
        assert response.status_code == 400
        assert "PDF" in response.json()["detail"]

    @patch("app.main.run_analysis", return_value=None)
    def test_accepts_pdf_upload(self, mock_run):
        """Should accept a valid PDF upload (mocked analysis)."""
        mock_run.return_value = self.MOCK_RESULT

        with open(SAMPLE_PDF, "rb") as f:
            response = client.post(
                "/v1/analyze",
                files={"file": ("TSLA.pdf", f, "application/pdf")},
                data={"query": "What is Tesla's revenue?"},
            )

        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "completed"
        assert "analysis" in data
        assert data["analysis"]["company"] == "Tesla, Inc."

    @patch("app.main.run_analysis", side_effect=RuntimeError("LLM error"))
    def test_handles_analysis_failure(self, mock_run):
        """Should return 500 if analysis pipeline crashes."""
        with open(SAMPLE_PDF, "rb") as f:
            response = client.post(
                "/v1/analyze",
                files={"file": ("TSLA.pdf", f, "application/pdf")},
                data={"query": "test"},
            )
        assert response.status_code == 500


class TestJobsEndpoint:
    """Tests for GET /v1/jobs/{job_id}."""

    def test_not_found(self):
        """Should return 404 for unknown job IDs."""
        response = client.get("/v1/jobs/nonexistent-id")
        assert response.status_code == 404
