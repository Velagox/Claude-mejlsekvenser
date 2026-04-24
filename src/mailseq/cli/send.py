from __future__ import annotations

import time
from datetime import datetime, timezone
from pathlib import Path

import typer

from . import ui


def send(
    sequence: str | None = typer.Option(None, "--sequence", help="Namn eller sökväg till sekvensfil."),
    list_id: int | None = typer.Option(None, "--list-id", help="HubSpot-list-ID."),
    filter_: list[str] = typer.Option([], "--filter", help="property=value, kan upprepas."),
    sequence_dir: Path = typer.Option(
        Path("./sequences"), "--dir", help="Katalog att söka sekvensnamn i."
    ),
    dry_run: bool = typer.Option(
        True,
        "--dry-run/--no-dry-run",
        help="Default: simulerar utskick. Kör med --no-dry-run för riktiga mejl.",
    ),
    confirm: bool = typer.Option(False, "--confirm", help="Bekräfta riktig körning."),
    pace: bool = typer.Option(
        True,
        "--pace/--no-pace",
        help="Sprid utskicken över dagen med jitter (rekommenderas starkt).",
    ),
    min_interval: int = typer.Option(
        45, "--min-interval", help="Minsta antal sekunder mellan utskick."
    ),
    max_interval: int = typer.Option(
        150, "--max-interval", help="Största antal sekunder mellan utskick."
    ),
    start_hour: int = typer.Option(9, "--start-hour", help="Tidigaste timme (lokal tid)."),
    end_hour: int = typer.Option(17, "--end-hour", help="Senaste timme (lokal tid)."),
    daily_cap: int | None = typer.Option(
        None, "--daily-cap", help="Max antal mejl per dag (default från GMAIL_DAILY_LIMIT)."
    ),
    watch: bool = typer.Option(
        True,
        "--watch/--no-watch",
        help="Stanna och skicka tills kön är tom (respekterar pacing). --no-watch skickar bara det som redan är due.",
    ),
) -> None:
    seq, seq_path = _resolve_sequence(sequence, sequence_dir)

    dry_run = _resolve_dry_run(dry_run, confirm)

    if not dry_run and daily_cap:
        import os

        os.environ["GMAIL_DAILY_LIMIT"] = str(daily_cap)
        from .. import config as config_mod

        config_mod.reset_settings_for_tests()

    contacts = _resolve_contacts(list_id, filter_)

    from ..scheduler.pacing import PacingPolicy
    from ..scheduler.worker import enqueue_sequence_run

    pacing_policy: PacingPolicy | None = None
    if pace and not dry_run and len(contacts) > 1:
        pacing_policy = PacingPolicy(
            min_seconds=min_interval,
            max_seconds=max_interval,
            business_hours=(start_hour != end_hour),
            start_hour=start_hour,
            end_hour=end_hour,
        )
        _show_pacing_estimate(len(contacts), pacing_policy)
        if not ui.confirm("Fortsätta med dessa pacing-inställningar?", default=True):
            raise typer.Exit(0)

    run_id = enqueue_sequence_run(seq, contacts, dry_run=dry_run, pacing=pacing_policy)

    if dry_run:
        ui.success(f"Dry-run schemalagd (run_id={run_id}).")
        _run_once(run_id, sequence_dir, dry_run=True)
        return

    ui.success(f"Sekvens startad (run_id={run_id}).")

    if watch:
        _run_watch_loop(run_id, sequence_dir)
    else:
        processed = _run_once(run_id, sequence_dir, dry_run=False)
        ui.info(
            f"Bearbetade {processed} jobb nu. "
            f"Kör 'tool send --sequence {seq.name} ...' igen (eller 'tool run {run_id}') "
            "för att plocka upp resten när de är due."
        )


def _resolve_sequence(name: str | None, sequence_dir: Path):
    from ..sequences.loader import discover_sequences, load_sequence_by_name

    if name:
        seq = load_sequence_by_name(name, sequence_dir)
        return seq, name

    found = discover_sequences(sequence_dir)
    if not found:
        ui.error(
            "Inga sekvensfiler hittades. Skapa en med [cyan]tool sequences new[/cyan] "
            "eller använd exemplet i [cyan]examples/welcome-sequence.yaml[/cyan]."
        )
        raise typer.Exit(2)

    if len(found) == 1:
        path, seq = found[0]
        ui.info(f"Använder enda sekvensen: [bold]{seq.name}[/bold] ({path})")
        return seq, str(path)

    ui.info("\nVilken sekvens vill du skicka?")
    options = [(str(path), f"{seq.name} ({len(seq.steps)} steg) – {path}") for path, seq in found]
    chosen = ui.choose("Välj sekvens", options)
    for path, seq in found:
        if str(path) == chosen:
            return seq, str(path)
    raise typer.Exit(2)


def _resolve_contacts(list_id: int | None, filter_: list[str]):
    from ..gdpr import filter_contacts
    from ..providers.hubspot import HubSpotClient

    hub = HubSpotClient.from_settings()

    if list_id is None and not filter_:
        ui.info("\nHämtar dina HubSpot-listor...")
        try:
            lists = hub.list_contact_lists(limit=50)
        except Exception as exc:  # noqa: BLE001
            ui.error(f"Kunde inte hämta listor från HubSpot: {exc}")
            raise typer.Exit(2) from exc
        if not lists:
            ui.error("Inga HubSpot-listor hittades. Skapa en i HubSpot och kör om.")
            raise typer.Exit(2)
        options = [
            (str(row["id"]), f"{row.get('name') or '(utan namn)'} – {row.get('size') or '?'} kontakter (ID {row['id']})")
            for row in lists
        ]
        list_id = int(ui.choose("\nVälj HubSpot-lista", options))

    raw = hub.fetch_contacts(
        list_id=list_id,
        filters=_parse_filters(filter_),
        limit=10_000,
    )
    contacts = filter_contacts(raw)
    skipped = len(raw) - len(contacts)
    ui.info(
        f"Matchade {len(raw)} kontakter "
        f"({skipped} exkluderade via opt-out, {len(contacts)} aktiva)."
    )
    if not contacts:
        ui.error("Inga kontakter att skicka till.")
        raise typer.Exit(2)
    return contacts


def _resolve_dry_run(dry_run: bool, confirm: bool) -> bool:
    if dry_run:
        return True
    if confirm:
        return False
    ui.warn(
        "\nDu är på väg att skicka [bold]riktiga[/bold] mejl.\n"
        "Dubbelkolla att sekvensen är granskad och att listan är rätt."
    )
    if ui.confirm("Är du säker på att du vill skicka på riktigt?", default=False):
        return False
    ui.info("Avbröt. Kör igen utan --no-dry-run för torrkörning.")
    raise typer.Exit(0)


def _show_pacing_estimate(n: int, policy) -> None:
    avg = (policy.min_seconds + policy.max_seconds) / 2
    total_seconds = n * avg
    hours = total_seconds / 3600
    ui.info(
        f"\nPacing: {policy.min_seconds}–{policy.max_seconds}s mellan utskick, "
        f"{policy.start_hour}:00–{policy.end_hour}:00 lokal tid."
    )
    ui.info(
        f"Uppskattad genomtvingningstid för {n} mejl: ~{hours:.1f} timmar "
        f"({policy.start_hour}:00 till {(policy.start_hour + hours):.1f}:00)."
    )
    if hours > (policy.end_hour - policy.start_hour):
        ui.warn(
            "Utskicken ryms inte inom en arbetsdag – resten fortsätter nästa dag "
            "under samma fönster."
        )


def _run_once(run_id: int, sequence_dir: Path, *, dry_run: bool) -> int:
    from ..scheduler.worker import run_pending_jobs

    kwargs = dict(
        run_id=run_id,
        dry_run=dry_run,
        sequence_loader=lambda name: _load_for_worker(name, sequence_dir),
    )
    if not dry_run:
        sender, logger_fn, updater, reply_check = _live_hooks()
        kwargs.update(
            gmail_sender=sender,
            hubspot_logger=logger_fn,
            hubspot_updater=updater,
            reply_check=reply_check,
        )
    return run_pending_jobs(**kwargs)


def _run_watch_loop(run_id: int, sequence_dir: Path) -> None:
    """Kör jobben i bakgrunden med live progress bar tills kön är tom."""
    from rich.progress import BarColumn, Progress, SpinnerColumn, TextColumn, TimeElapsedColumn

    from ..scheduler.queue import due_jobs as _due_jobs
    from ..scheduler.worker import run_pending_jobs

    total = _pending_total(run_id)
    if total == 0:
        ui.info("Inga jobb i kön.")
        return

    sender, logger_fn, updater, reply_check = _live_hooks()

    def process() -> int:
        return run_pending_jobs(
            run_id=run_id,
            dry_run=False,
            sequence_loader=lambda name: _load_for_worker(name, sequence_dir),
            gmail_sender=sender,
            hubspot_logger=logger_fn,
            hubspot_updater=updater,
            reply_check=reply_check,
        )

    done = 0
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        TextColumn("{task.completed}/{task.total}"),
        TimeElapsedColumn(),
        console=ui.console,
        transient=False,
    ) as progress:
        task = progress.add_task(f"Skickar sekvens (run {run_id})", total=total)
        try:
            while done < total:
                processed = process()
                done += processed
                progress.update(task, completed=done)
                if processed == 0:
                    next_in = _seconds_to_next_due(run_id)
                    if next_in is None:
                        break
                    sleep_for = max(5, min(int(next_in), 60))
                    progress.update(
                        task,
                        description=f"Väntar {sleep_for}s tills nästa är due…",
                    )
                    time.sleep(sleep_for)
                    progress.update(task, description=f"Skickar sekvens (run {run_id})")
        except KeyboardInterrupt:
            ui.warn("\nAvbröt. Resten står kvar i kön – kör om samma kommando senare.")
            return
    remaining = _pending_total(run_id)
    if remaining:
        ui.info(f"{remaining} jobb kvar (schemalagda senare). Kör kommandot igen vid behov.")
    else:
        ui.success("Alla mejl skickade.")


def _live_hooks():
    from ..providers.gmail import GmailSender
    from ..providers.hubspot import HubSpotClient
    from ..scheduler.reply_watch import ReplyWatcher

    sender = GmailSender.from_settings()
    hub = HubSpotClient.from_settings()
    watcher = ReplyWatcher.from_settings()

    def hubspot_logger(*, contact_id, subject, html_body, text_body, to_address, gmail_message_id):
        return hub.log_email_engagement(
            contact_id=contact_id,
            subject=subject,
            html_body=html_body,
            text_body=text_body,
            from_address=sender._from,  # type: ignore[attr-defined]
            to_address=to_address,
            gmail_message_id=gmail_message_id,
            timestamp=datetime.now(timezone.utc),
        )

    def hubspot_updater(*, contact_id, last_step, last_contacted_at):
        hub.update_contact_property(
            contact_id,
            {
                "mailseq_last_step": last_step,
                "mailseq_last_contacted_at": last_contacted_at.strftime("%Y-%m-%d"),
            },
        )

    return sender.send, hubspot_logger, hubspot_updater, watcher.has_reply


def _pending_total(run_id: int) -> int:
    from ..models import EnqueuedJob, JobStatus, session_scope

    with session_scope() as sess:
        return (
            sess.query(EnqueuedJob)
            .filter(EnqueuedJob.run_id == run_id, EnqueuedJob.status == JobStatus.PENDING)
            .count()
        )


def _seconds_to_next_due(run_id: int) -> float | None:
    from sqlalchemy import select

    from ..models import EnqueuedJob, JobStatus, session_scope

    with session_scope() as sess:
        next_at = sess.execute(
            select(EnqueuedJob.scheduled_at)
            .where(
                EnqueuedJob.run_id == run_id,
                EnqueuedJob.status == JobStatus.PENDING,
            )
            .order_by(EnqueuedJob.scheduled_at)
            .limit(1)
        ).scalar()
    if next_at is None:
        return None
    if next_at.tzinfo is None:
        next_at = next_at.replace(tzinfo=timezone.utc)
    delta = (next_at - datetime.now(timezone.utc)).total_seconds()
    return max(0.0, delta)


def _load_for_worker(name: str, sequence_dir: Path):
    from ..sequences.loader import load_sequence_by_name

    return load_sequence_by_name(name, sequence_dir)


def _parse_filters(items: list[str]) -> dict[str, str]:
    out: dict[str, str] = {}
    for item in items:
        if "=" not in item:
            raise typer.BadParameter(f"Filter '{item}' saknar '=' (förväntar property=value)")
        key, _, value = item.partition("=")
        out[key.strip()] = value.strip()
    return out
