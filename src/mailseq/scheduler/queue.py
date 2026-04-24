from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Iterable

from sqlalchemy import select

from ..models import (
    ContactState,
    EnqueuedJob,
    JobStatus,
    RunStatus,
    SendLog,
    SequenceRun,
    session_scope,
)
from ..providers.hubspot import Contact
from ..sequences.schema import Sequence
from .pacing import PacingPolicy


@dataclass
class RunSummary:
    run_id: int
    sequence_name: str
    status: str
    total_contacts: int
    sent_count: int
    paused_count: int
    started_at: datetime | None


def enqueue_run(
    sequence: Sequence,
    contacts: Iterable[Contact],
    *,
    dry_run: bool,
    account: str = "default",
    pacing: PacingPolicy | None = None,
) -> int:
    contacts_list = list(contacts)
    active = [c for c in contacts_list if not c.opted_out]
    now = datetime.now(timezone.utc)
    if pacing is None:
        first_step_times = [now] * len(active)
    else:
        first_step_times = pacing.schedule(len(active), start=now)

    with session_scope() as sess:
        run = SequenceRun(
            sequence_name=sequence.name,
            dry_run=dry_run,
            account=account,
            total_contacts=len(contacts_list),
            status=RunStatus.RUNNING,
        )
        sess.add(run)
        sess.flush()

        active_idx = 0
        for contact in contacts_list:
            if contact.opted_out:
                cs = ContactState(
                    run_id=run.id,
                    hubspot_id=contact.id,
                    email=contact.email or "",
                    status="skipped",
                    paused_reason="opted_out",
                    properties=contact.properties,
                )
                sess.add(cs)
                continue
            cs = ContactState(
                run_id=run.id,
                hubspot_id=contact.id,
                email=contact.email or "",
                status="active",
                properties=contact.properties,
            )
            sess.add(cs)
            sess.flush()

            contact_first = first_step_times[active_idx]
            active_idx += 1
            cumulative = contact_first
            for idx, step in enumerate(sequence.steps):
                if idx == 0:
                    scheduled = contact_first + step.delay
                    cumulative = scheduled
                else:
                    cumulative = cumulative + step.delay
                    scheduled = cumulative
                sess.add(
                    EnqueuedJob(
                        run_id=run.id,
                        contact_state_id=cs.id,
                        step_id=step.id,
                        step_index=idx,
                        scheduled_at=scheduled,
                        status=JobStatus.PENDING,
                    )
                )
        return run.id


def pause_run(run_id: int) -> None:
    with session_scope() as sess:
        run = sess.get(SequenceRun, run_id)
        if run is None:
            raise LookupError(f"Ingen sekvens med run_id={run_id}")
        run.status = RunStatus.PAUSED


def resume_run(run_id: int) -> None:
    with session_scope() as sess:
        run = sess.get(SequenceRun, run_id)
        if run is None:
            raise LookupError(f"Ingen sekvens med run_id={run_id}")
        if run.status == RunStatus.CANCELLED:
            raise ValueError("Sekvensen är avbruten och kan inte återupptas.")
        run.status = RunStatus.RUNNING


def list_runs() -> list[RunSummary]:
    with session_scope() as sess:
        runs = sess.execute(select(SequenceRun).order_by(SequenceRun.id.desc())).scalars().all()
        out: list[RunSummary] = []
        for r in runs:
            sent = (
                sess.query(SendLog)
                .filter(SendLog.run_id == r.id, SendLog.status == JobStatus.SENT)
                .count()
            )
            paused = (
                sess.query(ContactState)
                .filter(ContactState.run_id == r.id, ContactState.status == "paused")
                .count()
            )
            out.append(
                RunSummary(
                    run_id=r.id,
                    sequence_name=r.sequence_name,
                    status=r.status,
                    total_contacts=r.total_contacts,
                    sent_count=sent,
                    paused_count=paused,
                    started_at=r.started_at,
                )
            )
        return out


def due_jobs(run_id: int | None = None, *, now: datetime | None = None) -> list[int]:
    now = now or datetime.now(timezone.utc)
    with session_scope() as sess:
        q = (
            select(EnqueuedJob.id)
            .join(SequenceRun, SequenceRun.id == EnqueuedJob.run_id)
            .where(
                EnqueuedJob.status == JobStatus.PENDING,
                EnqueuedJob.scheduled_at <= now,
                SequenceRun.status == RunStatus.RUNNING,
            )
            .order_by(EnqueuedJob.scheduled_at)
        )
        if run_id is not None:
            q = q.where(EnqueuedJob.run_id == run_id)
        return list(sess.execute(q).scalars())
