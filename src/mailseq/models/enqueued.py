from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


class RunStatus:
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class JobStatus:
    PENDING = "pending"
    SENT = "sent"
    FAILED = "failed"
    SKIPPED = "skipped"
    PAUSED = "paused"


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class SequenceRun(Base):
    __tablename__ = "sequence_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    sequence_name: Mapped[str] = mapped_column(String(255), index=True)
    status: Mapped[str] = mapped_column(String(32), default=RunStatus.RUNNING, index=True)
    dry_run: Mapped[bool] = mapped_column(default=False)
    account: Mapped[str] = mapped_column(String(255), default="default", index=True)
    total_contacts: Mapped[int] = mapped_column(Integer, default=0)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    jobs: Mapped[list["EnqueuedJob"]] = relationship(
        back_populates="run", cascade="all, delete-orphan"
    )


class ContactState(Base):
    __tablename__ = "contact_states"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[int] = mapped_column(
        ForeignKey("sequence_runs.id", ondelete="CASCADE"), index=True
    )
    hubspot_id: Mapped[str] = mapped_column(String(64), index=True)
    email: Mapped[str] = mapped_column(String(320), index=True)
    status: Mapped[str] = mapped_column(String(32), default="active", index=True)
    last_step_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    last_thread_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    paused_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    properties: Mapped[dict] = mapped_column(JSON, default=dict)


class EnqueuedJob(Base):
    __tablename__ = "enqueued_jobs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[int] = mapped_column(
        ForeignKey("sequence_runs.id", ondelete="CASCADE"), index=True
    )
    contact_state_id: Mapped[int] = mapped_column(
        ForeignKey("contact_states.id", ondelete="CASCADE"), index=True
    )
    step_id: Mapped[str] = mapped_column(String(255))
    step_index: Mapped[int] = mapped_column(Integer)
    scheduled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    status: Mapped[str] = mapped_column(String(32), default=JobStatus.PENDING, index=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    last_error: Mapped[str | None] = mapped_column(String(1000), nullable=True)

    run: Mapped[SequenceRun] = relationship(back_populates="jobs")
