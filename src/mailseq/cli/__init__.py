from __future__ import annotations

import typer

from .. import __version__
from . import auth as auth_cmd
from . import contacts as contacts_cmd
from . import doctor as doctor_cmd
from . import send as send_cmd
from . import sequences as sequences_cmd
from . import setup as setup_cmd
from . import status as status_cmd

app = typer.Typer(
    name="mailseq",
    help=(
        "Skicka mejlsekvenser via Gmail till kontakter från HubSpot.\n\n"
        "Förstagångsanvändare: kör [bold]tool setup[/bold] och sedan [bold]tool send[/bold]."
    ),
    no_args_is_help=True,
    add_completion=False,
    rich_markup_mode="rich",
)

app.add_typer(auth_cmd.app, name="auth", help="OAuth-flöden för Gmail och HubSpot.")
app.add_typer(sequences_cmd.app, name="sequences", help="Lista, validera och skapa sekvenser.")
app.add_typer(contacts_cmd.app, name="contacts", help="Hämta kontakter och listor från HubSpot.")

app.command("setup", help="Interaktiv första uppsättning (börja här!).")(setup_cmd.setup)
app.command("doctor", help="Kolla att allt är korrekt uppsatt.")(doctor_cmd.doctor)
app.command("send", help="Skicka en sekvens. Kör utan flaggor för interaktivt läge.")(send_cmd.send)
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
