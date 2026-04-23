from __future__ import annotations

import typer

from . import ui

app = typer.Typer(help="OAuth-flöden.", no_args_is_help=True)


@app.command("gmail", help="Starta OAuth-flödet för Gmail.")
def gmail() -> None:
    from ..auth.gmail_oauth import authorize_gmail

    email = authorize_gmail()
    ui.success(f"Gmail auktoriserat för {email}.")


@app.command("hubspot", help="Starta OAuth-flödet för HubSpot.")
def hubspot() -> None:
    from ..auth.hubspot_oauth import authorize_hubspot

    hub_id = authorize_hubspot()
    ui.success(f"HubSpot auktoriserat (hub_id={hub_id}).")
