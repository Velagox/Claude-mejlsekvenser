from __future__ import annotations

import typer

from . import ui


def status() -> None:
    from ..scheduler.queue import list_runs

    runs = list_runs()
    if not runs:
        ui.info("Inga sekvenskörningar hittades.")
        return

    table = ui.new_table(
        "Sekvenskörningar",
        "run_id",
        "Sekvens",
        "Status",
        "Kontakter",
        "Skickade",
        "Pausade",
        "Startad",
    )
    for r in runs:
        table.add_row(
            str(r.run_id),
            r.sequence_name,
            r.status,
            str(r.total_contacts),
            str(r.sent_count),
            str(r.paused_count),
            r.started_at.isoformat(timespec="seconds") if r.started_at else "",
        )
    ui.console.print(table)


def pause(run_id: int = typer.Argument(..., help="run_id att pausa.")) -> None:
    from ..scheduler.queue import pause_run

    pause_run(run_id)
    ui.success(f"Pausade run_id={run_id}.")


def resume(run_id: int = typer.Argument(..., help="run_id att återuppta.")) -> None:
    from ..scheduler.queue import resume_run

    resume_run(run_id)
    ui.success(f"Återupptog run_id={run_id}.")
