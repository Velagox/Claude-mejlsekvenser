from __future__ import annotations

import typer

from . import ui

app = typer.Typer(help="Kontakter från HubSpot.", no_args_is_help=True)


@app.command("lists", help="Visa alla HubSpot-listor du har.")
def lists(
    limit: int = typer.Option(50, "--limit", help="Max antal listor att visa."),
) -> None:
    from ..providers.hubspot import HubSpotClient

    with HubSpotClient.from_settings() as hub:
        rows = hub.list_contact_lists(limit=limit)

    if not rows:
        ui.warn("Hittade inga listor.")
        raise typer.Exit(0)

    table = ui.new_table(f"HubSpot-listor (upp till {limit})", "ID", "Namn", "Antal", "Typ")
    for row in rows:
        table.add_row(
            str(row.get("id", "")),
            row.get("name", "") or "",
            str(row.get("size") or ""),
            str(row.get("processing_type") or ""),
        )
    ui.console.print(table)
    ui.info("\nKopiera ID:t på den lista du vill skicka till och använd det i [cyan]tool send[/cyan].")


@app.command("fetch", help="Förhandsvisa kontakter från HubSpot.")
def fetch(
    list_id: int | None = typer.Option(None, "--list-id", help="HubSpot-list-ID."),
    filter_: list[str] = typer.Option(
        [],
        "--filter",
        help="Filter på formen property=value, kan upprepas.",
    ),
    limit: int = typer.Option(25, "--limit", help="Antal att visa."),
) -> None:
    from ..providers.hubspot import HubSpotClient

    if list_id is None and not filter_:
        ui.error("Ange --list-id eller minst ett --filter.")
        ui.info("Tips: kör [cyan]tool contacts lists[/cyan] för att se dina list-ID:n.")
        raise typer.Exit(2)

    client = HubSpotClient.from_settings()
    contacts = client.fetch_contacts(list_id=list_id, filters=_parse_filters(filter_), limit=limit)

    table = ui.new_table(
        f"HubSpot-kontakter (visar upp till {limit})",
        "Id",
        "E-post",
        "Förnamn",
        "Efternamn",
        "Företag",
    )
    for c in contacts:
        table.add_row(
            str(c.id),
            c.email or "",
            c.first_name or "",
            c.last_name or "",
            c.company or "",
        )
    ui.console.print(table)
    ui.info(f"Totalt: {len(contacts)}")


def _parse_filters(items: list[str]) -> dict[str, str]:
    out: dict[str, str] = {}
    for item in items:
        if "=" not in item:
            raise typer.BadParameter(f"Filter '{item}' saknar '=' (förväntar property=value)")
        key, _, value = item.partition("=")
        out[key.strip()] = value.strip()
    return out
