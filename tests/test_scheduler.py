from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from cryptography.fernet import Fernet

import mailseq.config as config_mod
import mailseq.models.db as db_mod
from mailseq.models import (
    ContactState,
    EnqueuedJob,
    JobStatus,
    RunStatus,
    SendLog,
    SequenceRun,
    session_scope,
)
from mailseq.providers.hubspot import Contact
from mailseq.scheduler.queue import (
    due_jobs,
    enqueue_run,
    list_runs,
    pause_run,
    resume_run,
)
from mailseq.scheduler.rate_limit import DailyQuota
from mailseq.scheduler.worker import run_pending_jobs
from mailseq.sequences.schema import Sequence


@pytest.fixture(autouse=True)
def isolated_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("MAILSEQ_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("MAILSEQ_MASTER_KEY", Fernet.generate_key().decode("utf-8"))
    monkeypatch.setenv("GMAIL_DAILY_LIMIT", "500")
    config_mod.reset_settings_for_tests()
    db_mod.reset_for_tests()
    yield
    db_mod.reset_for_tests()
    config_mod.reset_settings_for_tests()


def _seq() -> Sequence:
    return Sequence.model_validate(
        {
            "name": "welcome",
            "steps": [
                {"id": "intro", "delay": "0h", "subject": "Hej {{ firstName }}", "body_text": "b"},
                {"id": "followup", "delay": "2d", "subject": "Uppföljning", "body_text": "b2"},
            ],
        }
    )


def _contacts() -> list[Contact]:
    return [
        Contact(
            id="1",
            email="a@example.com",
            first_name="Ada",
            opted_out=False,
            properties={"firstname": "Ada", "email": "a@example.com"},
        ),
        Contact(
            id="2",
            email="b@example.com",
            first_name="Bo",
            opted_out=True,
            properties={"firstname": "Bo", "email": "b@example.com"},
        ),
    ]


def test_enqueue_creates_jobs_and_skips_opted_out():
    run_id = enqueue_run(_seq(), _contacts(), dry_run=True)

    with session_scope() as sess:
        jobs = sess.query(EnqueuedJob).filter(EnqueuedJob.run_id == run_id).all()
        states = sess.query(ContactState).filter(ContactState.run_id == run_id).all()

    assert len(jobs) == 2
    assert [j.step_id for j in jobs] == ["intro", "followup"]
    assert len(states) == 2
    assert sorted(s.status for s in states) == ["active", "skipped"]


def test_schedule_offsets_use_step_delay():
    before = datetime.utcnow()
    run_id = enqueue_run(_seq(), [_contacts()[0]], dry_run=True)
    after = datetime.utcnow()
    with session_scope() as sess:
        jobs = (
            sess.query(EnqueuedJob)
            .filter(EnqueuedJob.run_id == run_id)
            .order_by(EnqueuedJob.step_index)
            .all()
        )
    scheduled_0 = jobs[0].scheduled_at.replace(tzinfo=None)
    scheduled_1 = jobs[1].scheduled_at.replace(tzinfo=None)
    assert before - timedelta(seconds=1) <= scheduled_0 <= after + timedelta(seconds=1)
    delta = scheduled_1 - scheduled_0
    assert timedelta(days=2) - timedelta(seconds=1) <= delta <= timedelta(days=2) + timedelta(seconds=1)


def test_due_jobs_respects_scheduled_time_and_run_status():
    run_id = enqueue_run(_seq(), [_contacts()[0]], dry_run=True)
    ready_now = due_jobs(run_id=run_id)
    assert len(ready_now) == 1

    ready_future = due_jobs(
        run_id=run_id, now=datetime.now(timezone.utc) + timedelta(days=3)
    )
    assert len(ready_future) == 2

    pause_run(run_id)
    assert due_jobs(run_id=run_id) == []
    resume_run(run_id)
    assert len(due_jobs(run_id=run_id)) == 1


def test_run_pending_jobs_dry_run_marks_skipped():
    run_id = enqueue_run(_seq(), [_contacts()[0]], dry_run=True)
    processed = run_pending_jobs(
        run_id=run_id,
        sequence_loader=lambda name: _seq(),
    )
    assert processed == 1
    with session_scope() as sess:
        jobs = sess.query(EnqueuedJob).filter(EnqueuedJob.run_id == run_id).all()
    statuses = sorted(j.status for j in jobs)
    assert JobStatus.SKIPPED in statuses
    assert JobStatus.PENDING in statuses


def test_run_pending_jobs_real_send_uses_sender_and_logger():
    run_id = enqueue_run(_seq(), [_contacts()[0]], dry_run=False)

    sent: list[dict] = []
    logged: list[dict] = []

    def sender(to, subject, text, html, thread_id):
        sent.append({"to": to, "subject": subject, "thread_id": thread_id})
        return {"message_id": "gmail-abc", "thread_id": "thr-1"}

    def hubspot_logger(*, contact_id, subject, html_body, text_body, to_address, gmail_message_id):
        logged.append({"contact": contact_id, "subject": subject, "msg_id": gmail_message_id})
        return "eng-1"

    processed = run_pending_jobs(
        run_id=run_id,
        sequence_loader=lambda name: _seq(),
        gmail_sender=sender,
        hubspot_logger=hubspot_logger,
    )
    assert processed == 1
    assert sent[0]["to"] == "a@example.com"
    assert sent[0]["subject"] == "Hej Ada"
    assert logged[0]["msg_id"] == "gmail-abc"

    with session_scope() as sess:
        log_rows = sess.query(SendLog).filter(SendLog.run_id == run_id).all()
        state = (
            sess.query(ContactState)
            .filter(ContactState.run_id == run_id, ContactState.hubspot_id == "1")
            .one()
        )
    assert len(log_rows) == 1
    assert log_rows[0].status == JobStatus.SENT
    assert log_rows[0].gmail_message_id == "gmail-abc"
    assert state.last_thread_id == "thr-1"


def test_reply_check_pauses_contact():
    run_id = enqueue_run(_seq(), [_contacts()[0]], dry_run=False)
    with session_scope() as sess:
        state = sess.query(ContactState).filter(ContactState.run_id == run_id).one()
        state.last_thread_id = "thr-existing"

    run_pending_jobs(
        run_id=run_id,
        sequence_loader=lambda name: _seq(),
        reply_check=lambda thread_id: True,
        gmail_sender=lambda **kw: (_ for _ in ()).throw(AssertionError("ska inte skickas")),
    )
    with session_scope() as sess:
        state = sess.query(ContactState).filter(ContactState.run_id == run_id).one()
        jobs = sess.query(EnqueuedJob).filter(EnqueuedJob.run_id == run_id).all()
    assert state.status == "paused"
    assert state.paused_reason == "reply"
    assert any(j.status == JobStatus.PAUSED for j in jobs)


def test_rate_limit_blocks_when_daily_exceeded(monkeypatch: pytest.MonkeyPatch):
    run_id = enqueue_run(_seq(), _contacts()[:1], dry_run=False)

    with session_scope() as sess:
        sess.add(
            SendLog(
                run_id=run_id,
                contact_hubspot_id="x",
                email="x@example.com",
                step_id="intro",
                status=JobStatus.SENT,
            )
        )

    quota = DailyQuota(limit=1)
    assert quota.can_send() is False


def test_list_runs_and_completion():
    run_id = enqueue_run(_seq(), [_contacts()[0]], dry_run=True)
    run_pending_jobs(
        run_id=run_id,
        sequence_loader=lambda name: _seq(),
        now=datetime.now(timezone.utc) + timedelta(days=10),
    )
    summaries = list_runs()
    assert len(summaries) == 1
    with session_scope() as sess:
        run = sess.get(SequenceRun, run_id)
    assert run.status == RunStatus.COMPLETED
