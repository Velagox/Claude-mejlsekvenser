from __future__ import annotations

import os
from pathlib import Path

import typer

from . import ui

ENV_PATH = Path(".env")
SEQ_DIR = Path("./sequences")


def _write_env(updates: dict[str, str]) -> None:
    """Uppdatera .env utan att rycka undan rader som redan finns."""
    existing: dict[str, str] = {}
    comments: list[str] = []
    if ENV_PATH.exists():
        for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                comments.append(line)
                continue
            if "=" in stripped:
                key, _, value = stripped.partition("=")
                existing[key.strip()] = value.strip()
    existing.update(updates)

    lines: list[str] = []
    if comments and comments[0].strip().startswith("#"):
        lines.extend(comments[:5])
    lines.append("")
    for key, value in existing.items():
        lines.append(f"{key}={value}")
    ENV_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


def setup() -> None:
    """Interaktiv setup som går igenom allt: Gmail, HubSpot, exempel-sekvens."""
    ui.heading("mailseq – första uppsättning")
    ui.info(
        "Hej! Jag guidar dig genom att koppla ihop verktyget med Gmail och HubSpot.\n"
        "Du behöver:\n"
        "  • Ett Gmail-konto du vill skicka ifrån\n"
        "  • Ett HubSpot-konto med kontakter\n"
        "  • ca 10 minuter"
    )
    if not ui.confirm("Redo att köra igång?", default=True):
        raise typer.Exit(0)

    _step_gmail()
    _step_hubspot()
    _step_example_sequence()

    ui.heading("Klart!")
    ui.success("Verktyget är konfigurerat.")
    ui.info("\nNästa steg:")
    ui.info("  [cyan]tool doctor[/cyan]         – verifiera att allt funkar")
    ui.info("  [cyan]tool contacts lists[/cyan]  – se dina HubSpot-listor")
    ui.info("  [cyan]tool send[/cyan]           – skicka ett utskick (dry-run som default)")


def _step_gmail() -> None:
    ui.step(1, 3, "[bold]Gmail[/bold] – ladda ner en OAuth-fil från Google")
    ui.info(
        "\nGör så här i en annan flik:\n"
        "  1. Gå till [link]https://console.cloud.google.com/[/link]\n"
        "  2. Skapa ett projekt (namn spelar ingen roll – t.ex. 'mailseq')\n"
        "  3. Sök fram [bold]Gmail API[/bold] och klicka [bold]Enable[/bold]\n"
        "  4. [bold]APIs & Services → OAuth consent screen[/bold]:\n"
        "       välj External, fyll i appnamn + din mejl som support, [bold]spara[/bold]\n"
        "       lägg till din egen mejl under [bold]Test users[/bold]\n"
        "  5. [bold]APIs & Services → Credentials → Create Credentials → OAuth client ID[/bold]\n"
        "       Application type: [bold]Desktop app[/bold]\n"
        "  6. Klicka på [bold]Download JSON[/bold]"
    )

    default_path = Path("./credentials/gmail_client_secret.json")
    default_path.parent.mkdir(parents=True, exist_ok=True)

    while True:
        provided = ui.ask(
            "\nKlistra in sökvägen till den nedladdade JSON-filen",
            default=str(default_path),
        )
        json_path = Path(provided).expanduser()
        if json_path.exists() and json_path.is_file():
            break
        ui.error(f"Hittar inte filen på {json_path}. Försök igen.")

    target = default_path
    if json_path.resolve() != target.resolve():
        target.write_bytes(json_path.read_bytes())
        ui.success(f"Kopierade till {target}")

    from_addr = ui.ask("Din Gmail-adress (den du ska skicka ifrån)")

    _write_env(
        {
            "GMAIL_CLIENT_SECRETS": str(target),
            "GMAIL_FROM_ADDRESS": from_addr,
        }
    )
    # Ladda om inställningar nu när .env är uppdaterad
    os.environ["GMAIL_CLIENT_SECRETS"] = str(target)
    os.environ["GMAIL_FROM_ADDRESS"] = from_addr
    from .. import config as config_mod

    config_mod.reset_settings_for_tests()

    ui.info("\nNu öppnas en webbläsare där du loggar in på Google och godkänner appen.")
    if ui.confirm("Kör OAuth-flödet nu?", default=True):
        from ..auth.gmail_oauth import authorize_gmail

        try:
            email = authorize_gmail()
            ui.success(f"Gmail auktoriserat för {email}.")
        except Exception as exc:  # noqa: BLE001
            ui.error(f"OAuth misslyckades: {exc}")
            ui.warn("Du kan köra 'tool auth gmail' senare.")
    else:
        ui.warn("Hoppade över Gmail-auktorisering. Kör 'tool auth gmail' senare.")


def _step_hubspot() -> None:
    ui.step(2, 3, "[bold]HubSpot[/bold] – skapa en Private App")
    ui.info(
        "\nGör så här i HubSpot:\n"
        "  1. Klicka på kugghjulet [bold]Settings[/bold] (uppe till höger)\n"
        "  2. [bold]Integrations → Private Apps → Create private app[/bold]\n"
        "  3. Namn: [bold]mailseq[/bold]\n"
        "  4. Gå till fliken [bold]Scopes[/bold] och kryssa för:\n"
        "       • crm.objects.contacts.read\n"
        "       • crm.objects.contacts.write\n"
        "       • crm.lists.read\n"
        "       • crm.schemas.contacts.read\n"
        "       • sales-email-read\n"
        "  5. Klicka [bold]Create app[/bold] → kopiera access-tokenet\n"
        "     (börjar med [bold]pat-[/bold])"
    )

    token = ui.ask("\nKlistra in ditt HubSpot Private App-token", password=True)

    _write_env(
        {
            "HUBSPOT_AUTH_METHOD": "private_app",
            "HUBSPOT_PRIVATE_APP_TOKEN": token,
        }
    )
    os.environ["HUBSPOT_AUTH_METHOD"] = "private_app"
    os.environ["HUBSPOT_PRIVATE_APP_TOKEN"] = token
    from .. import config as config_mod

    config_mod.reset_settings_for_tests()

    ui.info("Testar HubSpot-kopplingen...")
    try:
        from ..providers.hubspot import HubSpotClient

        with HubSpotClient.from_settings() as hub:
            lists = hub.list_contact_lists(limit=1)
        ui.success(f"HubSpot svarar. Hittade åtminstone {len(lists)} lista/or.")
    except Exception as exc:  # noqa: BLE001
        ui.error(f"Kunde inte nå HubSpot: {exc}")
        ui.warn("Dubbelkolla tokenet och scopes och kör 'tool doctor' senare.")


def _step_example_sequence() -> None:
    ui.step(3, 3, "[bold]Sekvens[/bold] – din första mejlmall")
    SEQ_DIR.mkdir(parents=True, exist_ok=True)

    target = SEQ_DIR / "welcome.yaml"
    if target.exists():
        ui.info(f"{target} finns redan – hoppar över.")
        return
    source = Path(__file__).resolve().parents[3] / "examples" / "welcome-sequence.yaml"
    if source.exists():
        target.write_text(source.read_text(encoding="utf-8"), encoding="utf-8")
        ui.success(f"Kopierade exempel till {target}")
        ui.info("Öppna filen i en textredigerare och skriv om mejltexterna.")
