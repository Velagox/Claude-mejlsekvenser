from __future__ import annotations

import base64
from dataclasses import dataclass
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import formataddr, make_msgid
from typing import Any

from tenacity import retry, retry_if_exception, stop_after_attempt, wait_exponential

from ..auth.gmail_oauth import load_gmail_credentials
from ..config import get_settings
from ..logging import get_logger

log = get_logger(__name__)


def _build_mime(
    *,
    from_address: str,
    to: str,
    subject: str,
    text: str | None,
    html: str | None,
    in_reply_to: str | None,
    references: str | None,
) -> tuple[str, str]:
    if text and html:
        msg = MIMEMultipart("alternative")
        msg.attach(MIMEText(text, "plain", "utf-8"))
        msg.attach(MIMEText(html, "html", "utf-8"))
    elif html:
        msg = MIMEText(html, "html", "utf-8")
    else:
        msg = MIMEText(text or "", "plain", "utf-8")

    msg["Subject"] = subject
    msg["From"] = formataddr(("", from_address))
    msg["To"] = to
    message_id = make_msgid()
    msg["Message-ID"] = message_id
    if in_reply_to:
        msg["In-Reply-To"] = in_reply_to
    if references:
        msg["References"] = references

    raw = base64.urlsafe_b64encode(msg.as_bytes()).decode("ascii")
    return raw, message_id


def _is_retryable(exc: BaseException) -> bool:
    try:
        from googleapiclient.errors import HttpError  # type: ignore
    except Exception:
        return False
    if isinstance(exc, HttpError):
        status = getattr(exc.resp, "status", None)
        if status in (429, 500, 502, 503, 504):
            return True
    return False


@dataclass
class GmailSendResult:
    message_id: str
    thread_id: str


class GmailSender:
    def __init__(self, service: Any, from_address: str) -> None:
        self._service = service
        self._from = from_address

    @classmethod
    def from_settings(cls, *, account: str | None = None) -> "GmailSender":
        from googleapiclient.discovery import build  # type: ignore

        settings = get_settings()
        creds = load_gmail_credentials(account)
        service = build("gmail", "v1", credentials=creds, cache_discovery=False)

        from_address = settings.gmail_from_address
        if not from_address:
            try:
                profile = service.users().getProfile(userId="me").execute()
                from_address = profile.get("emailAddress")
            except Exception:
                pass
        if not from_address:
            raise RuntimeError(
                "Avsändaradress saknas. Sätt GMAIL_FROM_ADDRESS i .env eller auktorisera ett Gmail-konto."
            )
        return cls(service=service, from_address=from_address)

    @retry(
        retry=retry_if_exception(_is_retryable),
        stop=stop_after_attempt(5),
        wait=wait_exponential(multiplier=1.0, min=1.0, max=60.0),
        reraise=True,
    )
    def send(
        self,
        *,
        to: str,
        subject: str,
        text: str | None,
        html: str | None,
        thread_id: str | None = None,
        in_reply_to: str | None = None,
        references: str | None = None,
    ) -> dict[str, str]:
        raw, message_id = _build_mime(
            from_address=self._from,
            to=to,
            subject=subject,
            text=text,
            html=html,
            in_reply_to=in_reply_to,
            references=references,
        )
        body: dict[str, Any] = {"raw": raw}
        if thread_id:
            body["threadId"] = thread_id
        result = self._service.users().messages().send(userId="me", body=body).execute()
        log.info("Gmail skickat: msg_id=%s thread=%s", result.get("id"), result.get("threadId"))
        return {
            "message_id": result.get("id") or "",
            "thread_id": result.get("threadId") or "",
            "rfc822_message_id": message_id,
        }
