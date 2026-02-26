"""
FastAPI server for the Financial Document Analyzer.

Endpoints:
    GET  /health           — Health check
    POST /v1/analyze       — Upload PDF + query → analysis JSON (sync or async)
    GET  /v1/jobs/{job_id} — Poll async job status + result
"""

from __future__ import annotations

import datetime
import json
import logging
import os
import time
import uuid
from typing import Optional

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import JSONResponse

from app.config import UPLOAD_DIR, MAX_PDF_SIZE_MB
from app.pdf import extract_text, file_hash
from app.db import create_tables, SessionLocal
from app.models import AnalysisJob, AnalysisResult, JobStatus

# ── Logging ──────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
)
logger = logging.getLogger("financial_analyzer")

# ── App ──────────────────────────────────────────────────────────────────────
app = FastAPI(
    title="Financial Document Analyzer",
    description="AI-powered financial document analysis using CrewAI agents.",
    version="1.0.0",
)


@app.on_event("startup")
def on_startup():
    """Create upload dir and DB tables on startup."""
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    create_tables()
    logger.info("Financial Document Analyzer started ✓")


# ═══════════════════════════════════════════════════════════════════════════
# GET /health
# ═══════════════════════════════════════════════════════════════════════════

@app.get("/health")
def health_check():
    """Health check endpoint."""
    return {"status": "healthy", "service": "financial-document-analyzer", "version": "1.0.0"}


# ═══════════════════════════════════════════════════════════════════════════
# POST /v1/analyze
# ═══════════════════════════════════════════════════════════════════════════

@app.post("/v1/analyze")
async def analyze_document(
    file: UploadFile = File(..., description="PDF file to analyze"),
    query: str = Form(
        default="Analyze this financial document and extract key metrics, risks, and opportunities.",
        description="Analysis query / question about the document",
    ),
    mode: str = Form(default="sync", description="'sync' for immediate result, 'async' for background job"),
):
    """Upload a PDF financial document and receive structured analysis.

    - **sync mode**: blocks until analysis is complete, returns result JSON.
    - **async mode**: enqueues a background job and returns a `job_id` to poll.
    """
    # Validate file type
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are accepted.")

    # Read and validate size
    content = await file.read()
    size_mb = len(content) / (1024 * 1024)
    if size_mb > MAX_PDF_SIZE_MB:
        raise HTTPException(
            status_code=413,
            detail=f"File too large ({size_mb:.1f} MB). Max: {MAX_PDF_SIZE_MB} MB.",
        )

    # Save to disk
    file_id = str(uuid.uuid4())
    file_path = os.path.join(UPLOAD_DIR, f"{file_id}.pdf")
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    with open(file_path, "wb") as f:
        f.write(content)

    # Compute hash
    doc_hash = file_hash(file_path)

    # Validate query
    if not query or not query.strip():
        query = "Analyze this financial document and extract key metrics, risks, and opportunities."

    # Create DB job record
    db = SessionLocal()
    try:
        job = AnalysisJob(
            id=file_id,
            status=JobStatus.PENDING,
            query=query.strip(),
            filename=file.filename,
            doc_hash=doc_hash,
            file_path=file_path,
        )
        db.add(job)
        db.commit()
    finally:
        db.close()

    # ── Async mode: enqueue to Celery ─────────────────────────────────────
    if mode == "async":
        try:
            from app.worker import analyze_document_task
            analyze_document_task.delay(file_id, file_path, query.strip())
            return JSONResponse(
                status_code=202,
                content={
                    "status": "accepted",
                    "job_id": file_id,
                    "message": "Analysis job enqueued. Poll /v1/jobs/{job_id} for results.",
                },
            )
        except Exception as exc:
            logger.warning("Celery not available, falling back to sync: %s", exc)
            # Fall through to sync processing

    # ── Sync mode: run directly ───────────────────────────────────────────
    db = SessionLocal()
    try:
        job = db.query(AnalysisJob).filter(AnalysisJob.id == file_id).first()
        job.status = JobStatus.PROCESSING
        db.commit()

        start = time.time()

        from app.crew import run_analysis
        result = run_analysis(file_path, query.strip())

        elapsed = round(time.time() - start, 2)

        # Compute text length for metadata
        try:
            text_len = len(extract_text(file_path))
        except Exception:
            text_len = 0

        # Save result
        db_result = AnalysisResult(
            job_id=file_id,
            result_json=json.dumps(result),
            processing_time_seconds=elapsed,
        )
        db.add(db_result)

        job.status = JobStatus.COMPLETED
        job.completed_at = datetime.datetime.utcnow()
        job.doc_text_length = float(text_len)
        db.commit()

        return {
            "status": "completed",
            "job_id": file_id,
            "query": query.strip(),
            "file_processed": file.filename,
            "processing_time_seconds": elapsed,
            "analysis": result,
        }

    except Exception as exc:
        logger.exception("Analysis failed for job %s", file_id)
        if job:
            job.status = JobStatus.FAILED
            job.error_message = str(exc)[:1000]
            db.commit()
        raise HTTPException(status_code=500, detail=f"Analysis failed: {str(exc)}")

    finally:
        db.close()


# ═══════════════════════════════════════════════════════════════════════════
# GET /v1/jobs/{job_id}
# ═══════════════════════════════════════════════════════════════════════════

@app.get("/v1/jobs/{job_id}")
def get_job_status(job_id: str):
    """Poll the status of an async analysis job."""
    db = SessionLocal()
    try:
        job = db.query(AnalysisJob).filter(AnalysisJob.id == job_id).first()
        if not job:
            raise HTTPException(status_code=404, detail=f"Job {job_id} not found.")

        response = {
            "job_id": job.id,
            "status": job.status.value if isinstance(job.status, JobStatus) else job.status,
            "query": job.query,
            "filename": job.filename,
            "created_at": job.created_at.isoformat() if job.created_at else None,
            "completed_at": job.completed_at.isoformat() if job.completed_at else None,
        }

        if job.status == JobStatus.COMPLETED and job.result:
            result_data = json.loads(job.result.result_json)
            response["analysis"] = result_data
            response["processing_time_seconds"] = job.result.processing_time_seconds

        if job.status == JobStatus.FAILED:
            response["error"] = job.error_message

        return response

    finally:
        db.close()


# ═══════════════════════════════════════════════════════════════════════════
# Entrypoint
# ═══════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=True)
