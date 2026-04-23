from __future__ import annotations

import typer

from .. import __version__
from . import auth as auth_cmd
from . import contacts as contacts_cmd
from . import send as send_cmd
from . import sequences as sequences_cmd
from . import status as status_cmd

app = typer.Typer(
    name="mailseq",
    help="Skicka mejlsekvenser via Gmail till kontakter från HubSpot.",
    no_args_is_help=True,
    add_completion=False,
)

app.add_typer(auth_cmd.app, name="auth", help="OAuth-flöden för Gmail och HubSpot.")
app.add_typer(sequences_cmd.app, name="sequences", help="Lista och validera sekvenser.")
app.add_typer(contacts_cmd.app, name="contacts", help="Hämta kontakter från HubSpot.")

app.command("send", help="Skicka en sekvens.")(send_cmd.send)
app.command("status", help="Visa status på pågående sekvenser.")(status_cmd.status)
app.command("pause", help="Pausa en pågående sekvens.")(status_cmd.pause)
app.command("resume", help="Återuppta en pausad sekvens.")(status_cmd.resume)


@app.callback()
def _root(
    version: bool = typer.Option(False, "--version", help="Visa version och avsluta."),
) -> None:
    if version:
        typer.echo(f"mailseq {__version__}")
        raise typer.Exit(0)


def main() -> None:
    app()


if __name__ == "__main__":
    main()
