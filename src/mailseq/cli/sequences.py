from __future__ import annotations

from pathlib import Path

import typer

from . import ui

app = typer.Typer(help="Sekvenshantering.", no_args_is_help=True)


@app.command("list", help="Lista tillgängliga sekvensfiler.")
def list_sequences(
    directory: Path = typer.Option(
        Path("./sequences"),
        "--dir",
        help="Katalog att söka i (default: ./sequences, faller tillbaka till cwd).",
    ),
) -> None:
    from ..sequences.loader import discover_sequences

    files = discover_sequences(directory)
    if not files:
        ui.warn(f"Inga sekvensfiler hittades i {directory} eller aktuell katalog.")
        raise typer.Exit(0)

    table = ui.new_table("Sekvenser", "Fil", "Namn", "Steg")
    for path, seq in files:
        table.add_row(str(path), seq.name, str(len(seq.steps)))
    ui.console.print(table)


@app.command("validate", help="Validera en sekvensfil.")
def validate(
    file: Path = typer.Argument(..., exists=True, dir_okay=False, readable=True),
) -> None:
    from ..sequences.loader import load_sequence

    seq = load_sequence(file)
    ui.success(f"Sekvens '{seq.name}' validerad ({len(seq.steps)} steg).")
