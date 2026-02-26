"""
SQLAlchemy ORM models for the Financial Document Analyzer.

Tables:
- analysis_jobs: tracks each analysis request
- analysis_results: stores the JSON output for completed jobs
"""

from __future__ import annotations

import datetime
import uuid

from sqlalchemy import Column, String, Text, Float, DateTime, ForeignKey, Enum as SAEnum
from sqlalchemy.orm import declarative_base, relationship
import enum

Base = declarative_base()


class JobStatus(str, enum.Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class AnalysisJob(Base):
    __tablename__ = "analysis_jobs"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    status = Column(SAEnum(JobStatus), default=JobStatus.PENDING, nullable=False)
    query = Column(Text, nullable=False)
    filename = Column(String(255), nullable=True)
    doc_hash = Column(String(64), nullable=True)  # SHA-256
    doc_text_length = Column(Float, nullable=True)
    file_path = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    completed_at = Column(DateTime, nullable=True)
    error_message = Column(Text, nullable=True)

    result = relationship("AnalysisResult", back_populates="job", uselist=False)


class AnalysisResult(Base):
    __tablename__ = "analysis_results"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    job_id = Column(String(36), ForeignKey("analysis_jobs.id"), nullable=False)
    result_json = Column(Text, nullable=False)  # JSON string
    processing_time_seconds = Column(Float, nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    job = relationship("AnalysisJob", back_populates="result")
