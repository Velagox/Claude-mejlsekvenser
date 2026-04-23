from __future__ import annotations

from pathlib import Path
from typing import Any

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow

from ..config import get_settings
from ..logging import get_logger
from .token_store import TokenStore

log = get_logger(__name__)

GMAIL_SCOPES = [
    "https://www.googleapis.com/auth/gmail.send",
    "https://www.googleapis.com/auth/gmail.readonly",
]

_TOKEN_KEY_PREFIX = "gmail:"


def _token_key(email: str | None) -> str:
    return f"{_TOKEN_KEY_PREFIX}{email or 'default'}"


def _creds_to_dict(creds: Credentials) -> dict[str, Any]:
    return {
        "token": creds.token,
        "refresh_token": creds.refresh_token,
        "token_uri": creds.token_uri,
        "client_id": creds.client_id,
        "client_secret": creds.client_secret,
        "scopes": list(creds.scopes or GMAIL_SCOPES),
        "expiry": creds.expiry.isoformat() if creds.expiry else None,
    }


def _dict_to_creds(data: dict[str, Any]) -> Credentials:
    expiry = data.get("expiry")
    creds = Credentials(
        token=data.get("token"),
        refresh_token=data.get("refresh_token"),
        token_uri=data.get("token_uri"),
        client_id=data.get("client_id"),
        client_secret=data.get("client_secret"),
        scopes=data.get("scopes") or GMAIL_SCOPES,
    )
    if expiry:
        from datetime import datetime

        try:
            creds.expiry = datetime.fromisoformat(expiry)
        except ValueError:
            pass
    return creds


def _require_client_secrets() -> Path:
    settings = get_settings()
    path = settings.gmail_client_secrets
    if not path.exists():
        raise FileNotFoundError(
            f"Hittar inte Gmail client secrets på {path}. "
            "Sätt GMAIL_CLIENT_SECRETS i .env eller lägg filen där."
        )
    return path


def authorize_gmail(account_label: str | None = None) -> str:
    settings = get_settings()
    settings.ensure_data_dir()
    flow = InstalledAppFlow.from_client_secrets_file(
        str(_require_client_secrets()), GMAIL_SCOPES
    )
    creds = flow.run_local_server(port=0, prompt="consent", open_browser=True)
    email = account_label or settings.gmail_from_address or _fetch_email(creds) or "default"

    store = TokenStore()
    store.set(_token_key(email), _creds_to_dict(creds))
    log.info("Lagrade Gmail-tokens för %s.", email)
    return email


def _fetch_email(creds: Credentials) -> str | None:
    try:
        from googleapiclient.discovery import build

        service = build("gmail", "v1", credentials=creds, cache_discovery=False)
        profile = service.users().getProfile(userId="me").execute()
        return profile.get("emailAddress")
    except Exception:
        return None


def load_gmail_credentials(email: str | None = None) -> Credentials:
    settings = get_settings()
    label = email or settings.gmail_from_address
    store = TokenStore()

    data = store.get(_token_key(label)) if label else None
    if data is None:
        remaining = [k for k in store.keys() if k.startswith(_TOKEN_KEY_PREFIX)]
        if not remaining:
            raise RuntimeError(
                "Inga Gmail-tokens hittades. Kör 'tool auth gmail' först."
            )
        data = store.get(remaining[0])
        assert data is not None
        label = remaining[0].removeprefix(_TOKEN_KEY_PREFIX)

    creds = _dict_to_creds(data)
    if not creds.valid:
        if creds.refresh_token:
            creds.refresh(Request())
            store.set(_token_key(label), _creds_to_dict(creds))
            log.info("Refreshade Gmail-token för %s.", label)
        else:
            raise RuntimeError(
                "Gmail-token är ogiltig och saknar refresh_token. "
                "Kör 'tool auth gmail' igen."
            )
    return creds
