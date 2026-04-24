from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Iterable

from ..config import get_settings
from ..logging import get_logger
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
from ..sequences.templating import build_context, render_html, render_text
from .pacing import PacingPolicy
from .queue import due_jobs, enqueue_run
from .rate_limit import DailyQuota

log = get_logger(__name__)


@dataclass
class RenderedEmail:
    to: str
    subject: str
    text: str | None
    html: str | None


def enqueue_sequence_run(
    sequence: Sequence,
    contacts: Iterable[Contact],
    *,
    dry_run: bool,
    account: str = "default",
    pacing: PacingPolicy | None = None,
) -> int:
    return enqueue_run(
        sequence, contacts, dry_run=dry_run, account=account, pacing=pacing
    )


def render_step_email(sequence: Sequence, step_id: str, contact_props: dict) -> RenderedEmail:
    step = next(s for s in sequence.steps if s.id == step_id)
    ctx = build_context(contact_props)
    subject = render_text(step.subject, ctx)
    text = render_text(step.body_text, ctx) if step.body_text else None
    html = render_html(step.body_html, ctx) if step.body_html else None
    to = contact_props.get("email") or ""
    return RenderedEmail(to=to, subject=subject, text=text, html=html)


def run_pending_jobs(
    *,
    run_id: int | None = None,
    dry_run: bool | None = None,
    sequence_loader=None,
    gmail_sender=None,
    hubspot_logger=None,
    hubspot_updater=None,
    reply_check=None,
    max_jobs: int | None = None,
    now: datetime | None = None,
) -> int:
    settings = get_settings()
    quota = DailyQuota(limit=settings.gmail_daily_limit)
    processed = 0
    job_ids = due_jobs(run_id=run_id, now=now)
    if max_jobs is not None:
        job_ids = job_ids[:max_jobs]

    for job_id in job_ids:
        result = _process_job(
            job_id=job_id,
            forced_dry_run=dry_run,
            quota=quota,
            sequence_loader=sequence_loader,
            gmail_sender=gmail_sender,
            hubspot_logger=hubspot_logger,
            hubspot_updater=hubspot_updater,
            reply_check=reply_check,
        )
        if result == "rate_limited":
            log.warning("Dagskvot slut. Avbryter batchen.")
            break
        processed += 1

    _finalise_completed_runs()
    return processed


def _process_job(
    *,
    job_id: int,
    forced_dry_run: bool | None,
    quota: DailyQuota,
    sequence_loader,
    gmail_sender,
    hubspot_logger,
    hubspot_updater,
    reply_check,
) -> str:
    with session_scope() as sess:
        job = sess.get(EnqueuedJob, job_id)
        if job is None or job.status != JobStatus.PENDING:
            return "skipped"
        run = sess.get(SequenceRun, job.run_id)
        state = sess.get(ContactState, job.contact_state_id)
        if run is None or state is None:
            return "skipped"
        if run.status != RunStatus.RUNNING:
            return "skipped"
        if state.status != "active":
            job.status = JobStatus.SKIPPED
            return "skipped"

        dry_run = run.dry_run if forced_dry_run is None else forced_dry_run

        if reply_check is not None and state.last_thread_id:
            if reply_check(state.last_thread_id):
                state.status = "paused"
                state.paused_reason = "reply"
                job.status = JobStatus.PAUSED
                log.info(
                    "Pausar kontakt %s i run %s — svar upptäckt.",
                    state.hubspot_id,
                    run.id,
                )
                return "paused"

        if sequence_loader is None:
            from ..sequences.loader import load_sequence_by_name

            sequence_loader = load_sequence_by_name

        sequence = sequence_loader(run.sequence_name)
        email = render_step_email(sequence, job.step_id, state.properties or {})

        if not email.to:
            job.status = JobStatus.FAILED
            job.last_error = "Kontakten saknar e-postadress."
            state.status = "skipped"
            state.paused_reason = "no_email"
            return "failed"

        if dry_run:
            log.info(
                "[DRY-RUN] run=%s contact=%s step=%s to=%s subject=%s",
                run.id,
                state.hubspot_id,
                job.step_id,
                email.to,
                email.subject,
            )
            sess.add(
                SendLog(
                    run_id=run.id,
                    contact_hubspot_id=state.hubspot_id,
                    email=email.to,
                    step_id=job.step_id,
                    status=JobStatus.SKIPPED,
                )
            )
            job.status = JobStatus.SKIPPED
            state.last_step_id = job.step_id
            return "dry_run"

        if not quota.can_send():
            return "rate_limited"

        if gmail_sender is None:
            from ..providers.gmail import GmailSender

            gmail_sender = GmailSender.from_settings(account=run.account).send

        try:
            result = gmail_sender(
                to=email.to,
                subject=email.subject,
                text=email.text,
                html=email.html,
                thread_id=state.last_thread_id,
            )
        except Exception as exc:
            job.status = JobStatus.FAILED
            job.attempts += 1
            job.last_error = str(exc)[:1000]
            log.exception("Gmail-utskick misslyckades: run=%s job=%s", run.id, job.id)
            return "failed"

        engagement_id: str | None = None
        if hubspot_logger is not None:
            try:
                engagement_id = hubspot_logger(
                    contact_id=state.hubspot_id,
                    subject=email.subject,
                    html_body=email.html,
                    text_body=email.text,
                    to_address=email.to,
                    gmail_message_id=result.get("message_id"),
                )
            except Exception:
                log.exception("HubSpot engagement-logg misslyckades (fortsätter).")

        sess.add(
            SendLog(
                run_id=run.id,
                contact_hubspot_id=state.hubspot_id,
                email=email.to,
                step_id=job.step_id,
                gmail_message_id=result.get("message_id"),
                gmail_thread_id=result.get("thread_id"),
                hubspot_engagement_id=engagement_id,
                status=JobStatus.SENT,
            )
        )
        job.status = JobStatus.SENT
        state.last_step_id = job.step_id
        state.last_thread_id = result.get("thread_id") or state.last_thread_id

        if hubspot_updater is not None:
            try:
                hubspot_updater(
                    contact_id=state.hubspot_id,
                    last_step=job.step_id,
                    last_contacted_at=datetime.now(timezone.utc),
                )
            except Exception:
                log.exception("HubSpot property-uppdatering misslyckades (fortsätter).")
        return "sent"


def _finalise_completed_runs() -> None:
    with session_scope() as sess:
        runs = (
            sess.query(SequenceRun)
            .filter(SequenceRun.status == RunStatus.RUNNING)
            .all()
        )
        for run in runs:
            pending = (
                sess.query(EnqueuedJob)
                .filter(
                    EnqueuedJob.run_id == run.id,
                    EnqueuedJob.status == JobStatus.PENDING,
                )
                .count()
            )
            if pending == 0:
                run.status = RunStatus.COMPLETED
                run.finished_at = datetime.now(timezone.utc)
