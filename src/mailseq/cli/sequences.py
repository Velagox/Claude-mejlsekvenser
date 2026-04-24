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


@app.command("new", help="Skapa en ny sekvens interaktivt.")
def new() -> None:
    import yaml

    ui.heading("Ny sekvens")
    name = ui.ask("Namn på sekvensen (t.ex. welcome, promo-april)")
    description = ui.ask("Kort beskrivning (visas i 'tool sequences list')", default="")
    stop_on_reply = ui.confirm("Pausa kontakten automatiskt om hen svarar?", default=True)

    steps: list[dict] = []
    step_num = 1
    while True:
        ui.info(f"\n[bold]Steg {step_num}[/bold]")
        step_id = ui.ask("Steg-id (kort, unikt inom sekvensen)", default=f"steg-{step_num}")
        delay = ui.ask(
            "Fördröjning sedan föregående steg (t.ex. 0h, 2d, 1w)",
            default="0h" if step_num == 1 else "2d",
        )
        subject = ui.ask("Ämnesrad (får innehålla {{ firstName }})")
        use_html = ui.confirm("Är mejlet HTML? (annars plaintext)", default=False)
        ui.info("Skriv texten – avsluta med en rad som bara innehåller END:")
        body_lines: list[str] = []
        while True:
            line = input()
            if line.strip() == "END":
                break
            body_lines.append(line)
        body = "\n".join(body_lines) + "\n"
        step = {"id": step_id, "delay": delay, "subject": subject}
        if use_html:
            step["body_html"] = body
        else:
            step["body_text"] = body
        steps.append(step)
        step_num += 1
        if not ui.confirm("Lägg till ett steg till?", default=False):
            break

    out = {"name": name, "stop_on_reply": stop_on_reply, "steps": steps}
    if description:
        out["description"] = description

    target_dir = Path("./sequences")
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / f"{name}.yaml"
    if target.exists() and not ui.confirm(f"{target} finns. Skriva över?", default=False):
        ui.warn("Avbröt.")
        raise typer.Exit(0)
    target.write_text(yaml.safe_dump(out, sort_keys=False, allow_unicode=True), encoding="utf-8")

    from ..sequences.loader import load_sequence

    try:
        load_sequence(target)
    except Exception as exc:  # noqa: BLE001
        ui.error(f"Filen sparades men är ogiltig: {exc}")
        raise typer.Exit(1) from exc

    ui.success(f"Sparade {target}")
