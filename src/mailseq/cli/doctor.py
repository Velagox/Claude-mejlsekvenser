from __future__ import annotations

from pathlib import Path

from . import ui


def doctor() -> None:
    """Kör en diagnostik som kontrollerar att allt är korrekt uppsatt."""
    ui.heading("mailseq – diagnostik")

    ok = True
    ok &= _check_env()
    ok &= _check_gmail_credentials()
    ok &= _check_gmail_token()
    ok &= _check_hubspot()
    ok &= _check_sequences()

    ui.info("")
    if ok:
        ui.success("Allt ser bra ut. Du kan köra 'tool send'.")
    else:
        ui.warn("Några saker saknas. Åtgärda ovan och kör 'tool doctor' igen.")


def _check_env() -> bool:
    from ..config import get_settings, reset_settings_for_tests

    reset_settings_for_tests()
    settings = get_settings()

    if not Path(".env").exists():
        ui.error(".env saknas. Kör [cyan]tool setup[/cyan] först.")
        return False
    ui.success(".env finns.")

    if not settings.gmail_from_address:
        ui.warn("GMAIL_FROM_ADDRESS saknas i .env.")
        return False
    ui.success(f"Avsändare: {settings.gmail_from_address}")
    return True


def _check_gmail_credentials() -> bool:
    from ..config import get_settings

    path = get_settings().gmail_client_secrets
    if not path.exists():
        ui.error(f"Gmail-credentials saknas på {path}. Kör [cyan]tool setup[/cyan].")
        return False
    ui.success(f"Gmail client_secrets OK ({path}).")
    return True


def _check_gmail_token() -> bool:
    try:
        from ..auth.gmail_oauth import load_gmail_credentials

        creds = load_gmail_credentials()
        if not creds.valid:
            ui.warn("Gmail-token är ogiltig. Kör [cyan]tool auth gmail[/cyan].")
            return False
        ui.success("Gmail-token är giltig.")
        return True
    except Exception as exc:  # noqa: BLE001
        ui.error(f"Gmail-token saknas eller kan inte läsas: {exc}")
        ui.info("  Kör [cyan]tool auth gmail[/cyan] för att logga in.")
        return False


def _check_hubspot() -> bool:
    try:
        from ..providers.hubspot import HubSpotClient

        with HubSpotClient.from_settings() as hub:
            lists = hub.list_contact_lists(limit=1)
        ui.success(f"HubSpot OK (hittade {len(lists)} lista).")
        return True
    except Exception as exc:  # noqa: BLE001
        ui.error(f"HubSpot-anrop misslyckades: {exc}")
        ui.info("  Kör [cyan]tool setup[/cyan] och dubbelkolla token + scopes.")
        return False


def _check_sequences() -> bool:
    seq_dir = Path("./sequences")
    if not seq_dir.exists():
        ui.warn("Katalogen ./sequences saknas. Kör [cyan]tool sequences new[/cyan].")
        return False
    files = list(seq_dir.glob("*.yaml")) + list(seq_dir.glob("*.yml")) + list(seq_dir.glob("*.json"))
    if not files:
        ui.warn("Inga sekvensfiler i ./sequences.")
        return False
    ui.success(f"Hittade {len(files)} sekvensfil(er).")
    return True
