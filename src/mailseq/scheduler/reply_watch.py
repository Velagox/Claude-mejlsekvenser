from __future__ import annotations

from typing import Any

from ..auth.gmail_oauth import load_gmail_credentials
from ..config import get_settings
from ..logging import get_logger

log = get_logger(__name__)


class ReplyWatcher:
    def __init__(self, service: Any, own_address: str) -> None:
        self._service = service
        self._own = own_address.lower()

    @classmethod
    def from_settings(cls, *, account: str | None = None) -> "ReplyWatcher":
        from googleapiclient.discovery import build  # type: ignore

        settings = get_settings()
        creds = load_gmail_credentials(account)
        service = build("gmail", "v1", credentials=creds, cache_discovery=False)
        own = settings.gmail_from_address
        if not own:
            try:
                own = service.users().getProfile(userId="me").execute().get("emailAddress", "")
            except Exception:
                own = ""
        return cls(service=service, own_address=own or "")

    def has_reply(self, thread_id: str) -> bool:
        if not thread_id:
            return False
        try:
            thread = (
                self._service.users()
                .threads()
                .get(userId="me", id=thread_id, format="metadata", metadataHeaders=["From"])
                .execute()
            )
        except Exception:
            log.exception("Kunde inte läsa tråd %s", thread_id)
            return False

        messages = thread.get("messages", [])
        for msg in messages:
            headers = (msg.get("payload") or {}).get("headers") or []
            from_header = next(
                (h["value"] for h in headers if h.get("name", "").lower() == "from"),
                "",
            ).lower()
            label_ids = set(msg.get("labelIds") or [])
            if "SENT" in label_ids:
                continue
            if self._own and self._own in from_header:
                continue
            return True
        return False
