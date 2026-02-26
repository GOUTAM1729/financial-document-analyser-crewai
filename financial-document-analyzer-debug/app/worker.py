"""
Celery worker for asynchronous document analysis.

Start with:
    celery -A app.worker worker --loglevel=info

Requires Redis: set REDIS_URL in .env (default: redis://localhost:6379/0)
"""

from __future__ import annotations

import datetime
import json
import logging
import time

from celery import Celery

from app.config import REDIS_URL

logger = logging.getLogger(__name__)

celery_app = Celery(
    "financial_analyzer",
    broker=REDIS_URL,
    backend=REDIS_URL,
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    result_expires=3600,  # 1 hour
)


@celery_app.task(bind=True, name="analyze_document")
def analyze_document_task(self, job_id: str, file_path: str, query: str) -> dict:
    """Run the CrewAI analysis pipeline asynchronously.

    Updates the DB job record with status and results.
    """
    from app.db import SessionLocal
    from app.models import AnalysisJob, AnalysisResult, JobStatus
    from app.crew import run_analysis

    db = SessionLocal()
    try:
        job = db.query(AnalysisJob).filter(AnalysisJob.id == job_id).first()
        if not job:
            raise ValueError(f"Job {job_id} not found")

        job.status = JobStatus.PROCESSING
        db.commit()

        start = time.time()
        result = run_analysis(file_path, query)
        elapsed = time.time() - start

        # Save result
        db_result = AnalysisResult(
            job_id=job_id,
            result_json=json.dumps(result),
            processing_time_seconds=round(elapsed, 2),
        )
        db.add(db_result)

        job.status = JobStatus.COMPLETED
        job.completed_at = datetime.datetime.utcnow()
        db.commit()

        return {"status": "completed", "job_id": job_id}

    except Exception as exc:
        logger.exception("Analysis task failed for job %s", job_id)
        if job:
            job.status = JobStatus.FAILED
            job.error_message = str(exc)[:1000]
            db.commit()
        raise

    finally:
        db.close()
