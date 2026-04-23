from __future__ import annotations

from pathlib import Path

import typer

from . import ui


def send(
    sequence: str = typer.Option(..., "--sequence", help="Namn eller sökväg till sekvensfil."),
    list_id: int | None = typer.Option(None, "--list-id", help="HubSpot-list-ID."),
    filter_: list[str] = typer.Option([], "--filter", help="property=value, kan upprepas."),
    sequence_dir: Path = typer.Option(
        Path("./sequences"), "--dir", help="Katalog att söka sekvensnamn i."
    ),
    dry_run: bool = typer.Option(
        True,
        "--dry-run/--no-dry-run",
        help="Default: simulerar utskick. Kör med --no-dry-run --confirm för riktiga mejl.",
    ),
    confirm: bool = typer.Option(False, "--confirm", help="Bekräfta riktig körning."),
) -> None:
    from datetime import datetime, timezone

    from ..providers.hubspot import HubSpotClient
    from ..scheduler.worker import enqueue_sequence_run, run_pending_jobs
    from ..sequences.loader import load_sequence_by_name

    if list_id is None and not filter_:
        ui.error("Ange --list-id eller minst ett --filter.")
        raise typer.Exit(2)

    seq = load_sequence_by_name(sequence, sequence_dir)

    if not dry_run and not confirm:
        ui.error("Riktig körning kräver både --no-dry-run och --confirm.")
        raise typer.Exit(2)

    from ..gdpr import filter_contacts

    hub = HubSpotClient.from_settings()
    raw_contacts = hub.fetch_contacts(
        list_id=list_id,
        filters=_parse_filters(filter_),
        limit=10_000,
    )
    contacts = filter_contacts(raw_contacts)
    skipped = len(raw_contacts) - len(contacts)
    ui.info(
        f"Matchade {len(raw_contacts)} kontakter för sekvens '{seq.name}' "
        f"({skipped} exkluderade via opt-out)."
    )

    run_id = enqueue_sequence_run(seq, contacts, dry_run=dry_run)

    if dry_run:
        ui.success(f"Dry-run schemalagd (run_id={run_id}).")
        run_pending_jobs(
            run_id=run_id,
            dry_run=True,
            sequence_loader=lambda name: _load_for_worker(name, sequence_dir),
        )
        return

    ui.success(f"Sekvens startad (run_id={run_id}).")

    from ..providers.gmail import GmailSender
    from ..scheduler.reply_watch import ReplyWatcher

    sender = GmailSender.from_settings()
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

    processed = run_pending_jobs(
        run_id=run_id,
        dry_run=False,
        sequence_loader=lambda name: _load_for_worker(name, sequence_dir),
        gmail_sender=sender.send,
        hubspot_logger=hubspot_logger,
        hubspot_updater=hubspot_updater,
        reply_check=watcher.has_reply,
    )
    ui.info(f"Bearbetade {processed} jobb i denna körning.")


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
