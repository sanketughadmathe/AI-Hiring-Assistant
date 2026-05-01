"""
SQLAlchemy ORM models for the AI Hiring Assistant.

These mirror the AlloyDB schema defined in migrations/001_initial_schema.sql.
Used primarily for type hints and structured data access.
"""

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    SmallInteger,
    String,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, relationship


class Base(DeclarativeBase):
    """Base class for all ORM models."""
    pass


class Job(Base):
    """Represents a job posting / job description."""

    __tablename__ = "jobs"

    job_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    title = Column(String(255), nullable=False)
    description = Column(Text)
    requirements = Column(ARRAY(Text))
    status = Column(
        String(50),
        default="open",
        server_default=text("'open'"),
    )
    bias_score = Column(SmallInteger, nullable=False, default=0, server_default=text("0"))
    bias_detected = Column(Boolean, nullable=False, default=False, server_default=text("FALSE"))
    bias_flags = Column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))
    bias_summary = Column(Text)
    bias_checked_at = Column(DateTime(timezone=True))
    created_at = Column(DateTime(timezone=True), server_default=text("NOW()"))
    updated_at = Column(DateTime(timezone=True), server_default=text("NOW()"))

    # Relationships
    candidates = relationship("Candidate", back_populates="job", lazy="selectin")

    __table_args__ = (
        CheckConstraint(
            "status IN ('open', 'closed', 'draft', 'paused')",
            name="ck_jobs_status",
        ),
    )

    def __repr__(self) -> str:
        return f"<Job(job_id={self.job_id}, title='{self.title}', status='{self.status}')>"


class Candidate(Base):
    """Represents a candidate in the hiring pipeline."""

    __tablename__ = "candidates"

    candidate_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(255), nullable=False)
    email = Column(String(255), nullable=False)
    phone = Column(String(20))
    job_id = Column(UUID(as_uuid=True), ForeignKey("jobs.job_id", ondelete="SET NULL"))
    status = Column(
        String(50),
        default="Applied",
        server_default=text("'Applied'"),
    )
    interview_scheduled = Column(Boolean, default=False, server_default=text("FALSE"))
    interview_datetime = Column(DateTime(timezone=True))
    notes = Column(Text)
    created_at = Column(DateTime(timezone=True), server_default=text("NOW()"))
    updated_at = Column(DateTime(timezone=True), server_default=text("NOW()"))

    # Relationships
    job = relationship("Job", back_populates="candidates")
    communications = relationship("Communication", back_populates="candidate", lazy="selectin")
    interview_logs = relationship("InterviewLog", back_populates="candidate", lazy="selectin")

    __table_args__ = (
        CheckConstraint(
            "status IN ('Applied', 'Screening', 'Interview', 'Offer', 'Hired', 'Rejected')",
            name="ck_candidates_status",
        ),
    )

    def __repr__(self) -> str:
        return (
            f"<Candidate(candidate_id={self.candidate_id}, "
            f"name='{self.name}', status='{self.status}')>"
        )


class Communication(Base):
    """Logs emails and messages sent to candidates."""

    __tablename__ = "communications"

    comm_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    candidate_id = Column(
        UUID(as_uuid=True),
        ForeignKey("candidates.candidate_id", ondelete="CASCADE"),
    )
    type = Column(String(100), nullable=False)
    subject = Column(String(255))
    body = Column(Text)
    sent_at = Column(DateTime(timezone=True), server_default=text("NOW()"))

    # Relationships
    candidate = relationship("Candidate", back_populates="communications")

    __table_args__ = (
        CheckConstraint(
            "type IN ('acknowledgement', 'interview_invite', 'rejection', "
            "'offer', 'follow_up', 'other')",
            name="ck_communications_type",
        ),
    )

    def __repr__(self) -> str:
        return (
            f"<Communication(comm_id={self.comm_id}, "
            f"type='{self.type}', subject='{self.subject}')>"
        )


class InterviewLog(Base):
    """Tracks scheduled interviews and their Google Calendar events."""

    __tablename__ = "interview_logs"

    log_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    candidate_id = Column(
        UUID(as_uuid=True),
        ForeignKey("candidates.candidate_id", ondelete="CASCADE"),
    )
    calendar_event_id = Column(String(255))
    scheduled_at = Column(DateTime(timezone=True))
    interviewer = Column(String(255))
    interviewer_email = Column(String(255), nullable=False)
    status = Column(
        String(50),
        default="scheduled",
        server_default=text("'scheduled'"),
    )
    created_at = Column(DateTime(timezone=True), server_default=text("NOW()"))

    # Relationships
    candidate = relationship("Candidate", back_populates="interview_logs")

    __table_args__ = (
        CheckConstraint(
            "status IN ('scheduled', 'completed', 'cancelled', 'rescheduled')",
            name="ck_interview_logs_status",
        ),
    )

    def __repr__(self) -> str:
        return (
            f"<InterviewLog(log_id={self.log_id}, "
            f"interviewer='{self.interviewer}', status='{self.status}')>"
        )
