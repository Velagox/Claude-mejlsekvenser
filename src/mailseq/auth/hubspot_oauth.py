from __future__ import annotations

import http.server
import secrets
import time
import urllib.parse
import webbrowser
from datetime import datetime, timedelta, timezone

import httpx

from ..config import get_settings
from ..logging import get_logger
from .token_store import TokenStore

log = get_logger(__name__)

AUTHORIZE_URL = "https://app.hubspot.com/oauth/authorize"
TOKEN_URL = "https://api.hubapi.com/oauth/v1/token"
DEFAULT_SCOPES = [
    "crm.objects.contacts.read",
    "crm.objects.contacts.write",
    "crm.lists.read",
    "crm.schemas.contacts.read",
    "sales-email-read",
]

_KEY = "hubspot:oauth"


class _Handler(http.server.BaseHTTPRequestHandler):
    code_holder: dict[str, str] = {}
    expected_state: str = ""

    def do_GET(self) -> None:  # noqa: N802
        parsed = urllib.parse.urlparse(self.path)
        params = urllib.parse.parse_qs(parsed.query)
        state = (params.get("state") or [""])[0]
        if state != self.expected_state:
            self.send_response(400)
            self.end_headers()
            self.wfile.write(b"State mismatch.")
            return
        code = (params.get("code") or [""])[0]
        self.code_holder["code"] = code
        self.send_response(200)
        self.end_headers()
        self.wfile.write("HubSpot auktoriserat. Du kan stänga den här fliken.".encode("utf-8"))

    def log_message(self, *args) -> None:  # noqa: D401
        return


def authorize_hubspot() -> str:
    settings = get_settings()
    if not settings.hubspot_client_id or not settings.hubspot_client_secret:
        raise RuntimeError(
            "HUBSPOT_CLIENT_ID och HUBSPOT_CLIENT_SECRET måste vara satta för OAuth-flödet."
        )
    redirect = urllib.parse.urlparse(settings.hubspot_redirect_uri)
    host = redirect.hostname or "localhost"
    port = redirect.port or 8765

    state = secrets.token_urlsafe(16)
    _Handler.expected_state = state
    _Handler.code_holder.clear()

    params = {
        "client_id": settings.hubspot_client_id,
        "redirect_uri": settings.hubspot_redirect_uri,
        "scope": " ".join(DEFAULT_SCOPES),
        "state": state,
    }
    url = f"{AUTHORIZE_URL}?{urllib.parse.urlencode(params)}"
    log.info("Öppnar HubSpot OAuth: %s", url)
    webbrowser.open(url)

    server = http.server.HTTPServer((host, port), _Handler)
    deadline = time.time() + 300
    while "code" not in _Handler.code_holder and time.time() < deadline:
        server.handle_request()
    server.server_close()
    code = _Handler.code_holder.get("code")
    if not code:
        raise RuntimeError("HubSpot OAuth: ingen auktoriseringskod mottagen.")

    token_data = _exchange_code(code)
    _persist(token_data)
    hub_id = str(_introspect(token_data["access_token"]))
    return hub_id


def _exchange_code(code: str) -> dict:
    settings = get_settings()
    data = {
        "grant_type": "authorization_code",
        "client_id": settings.hubspot_client_id,
        "client_secret": settings.hubspot_client_secret,
        "redirect_uri": settings.hubspot_redirect_uri,
        "code": code,
    }
    resp = httpx.post(TOKEN_URL, data=data, timeout=30)
    resp.raise_for_status()
    return resp.json()


def _refresh(refresh_token: str) -> dict:
    settings = get_settings()
    data = {
        "grant_type": "refresh_token",
        "client_id": settings.hubspot_client_id,
        "client_secret": settings.hubspot_client_secret,
        "refresh_token": refresh_token,
    }
    resp = httpx.post(TOKEN_URL, data=data, timeout=30)
    resp.raise_for_status()
    return resp.json()


def _introspect(access_token: str) -> int | str:
    try:
        resp = httpx.get(
            "https://api.hubapi.com/oauth/v1/access-tokens/" + access_token, timeout=30
        )
        resp.raise_for_status()
        return resp.json().get("hub_id", "")
    except Exception:
        return ""


def _persist(token_data: dict) -> None:
    expires_in = int(token_data.get("expires_in", 3600))
    expires_at = datetime.now(timezone.utc) + timedelta(seconds=expires_in - 60)
    TokenStore().set(
        _KEY,
        {
            "access_token": token_data["access_token"],
            "refresh_token": token_data.get("refresh_token"),
            "expires_at": expires_at.isoformat(),
        },
    )


def load_hubspot_access_token() -> str:
    store = TokenStore()
    data = store.get(_KEY)
    if data is None:
        raise RuntimeError("Inga HubSpot OAuth-tokens lagrade. Kör 'tool auth hubspot'.")
    expires_at = datetime.fromisoformat(data["expires_at"])
    if expires_at > datetime.now(timezone.utc):
        return data["access_token"]
    if not data.get("refresh_token"):
        raise RuntimeError("HubSpot-token är utgången och saknar refresh_token.")
    refreshed = _refresh(data["refresh_token"])
    _persist({**refreshed, "refresh_token": refreshed.get("refresh_token") or data["refresh_token"]})
    return refreshed["access_token"]
