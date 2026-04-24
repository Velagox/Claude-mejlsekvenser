from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Iterable

import httpx
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from ..config import HubSpotAuthMethod, get_settings
from ..logging import get_logger

log = get_logger(__name__)

HUBSPOT_BASE = "https://api.hubapi.com"

DEFAULT_CONTACT_PROPERTIES = [
    "email",
    "firstname",
    "lastname",
    "company",
    "phone",
    "jobtitle",
    "lifecyclestage",
    "website",
    "hs_email_optout",
]


class HubSpotError(Exception):
    pass


class HubSpotRateLimited(HubSpotError):
    pass


@dataclass
class Contact:
    id: str
    email: str | None
    first_name: str | None = None
    last_name: str | None = None
    company: str | None = None
    opted_out: bool = False
    properties: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_api(cls, raw: dict[str, Any]) -> "Contact":
        props = raw.get("properties", {}) or {}
        return cls(
            id=str(raw["id"]),
            email=props.get("email"),
            first_name=props.get("firstname"),
            last_name=props.get("lastname"),
            company=props.get("company"),
            opted_out=_truthy(props.get("hs_email_optout")),
            properties=dict(props),
        )


def _truthy(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    return str(value).strip().lower() in {"true", "1", "yes"}


_RETRYABLE = (HubSpotRateLimited, httpx.TransportError, httpx.ReadTimeout)


class HubSpotClient:
    def __init__(self, token: str, *, client: httpx.Client | None = None) -> None:
        self._token = token
        self._client = client or httpx.Client(base_url=HUBSPOT_BASE, timeout=30.0)

    @classmethod
    def from_settings(cls) -> "HubSpotClient":
        settings = get_settings()
        if settings.hubspot_auth_method == HubSpotAuthMethod.PRIVATE_APP:
            if not settings.hubspot_private_app_token:
                raise HubSpotError(
                    "HUBSPOT_PRIVATE_APP_TOKEN saknas. "
                    "Skapa en Private App i HubSpot och klistra in tokenet i .env."
                )
            return cls(settings.hubspot_private_app_token)
        from ..auth.hubspot_oauth import load_hubspot_access_token

        return cls(load_hubspot_access_token())

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> "HubSpotClient":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    @retry(
        retry=retry_if_exception_type(_RETRYABLE),
        stop=stop_after_attempt(5),
        wait=wait_exponential(multiplier=1.0, min=1.0, max=30.0),
        reraise=True,
    )
    def _request(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        headers = kwargs.pop("headers", {}) or {}
        headers["Authorization"] = f"Bearer {self._token}"
        headers.setdefault("Content-Type", "application/json")
        resp = self._client.request(method, path, headers=headers, **kwargs)
        if resp.status_code == 429:
            log.warning("HubSpot rate-limit (429). Backar av.")
            raise HubSpotRateLimited("HubSpot returnerade 429.")
        if resp.status_code >= 500:
            raise HubSpotRateLimited(f"HubSpot 5xx: {resp.status_code}")
        if resp.status_code >= 400:
            raise HubSpotError(
                f"HubSpot {method} {path} -> {resp.status_code}: {resp.text[:200]}"
            )
        return resp

    def list_contact_lists(self, *, limit: int = 50) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        offset = 0
        page_size = min(limit, 50)
        while len(out) < limit:
            body = {
                "count": page_size,
                "offset": offset,
                "processingTypes": ["MANUAL", "DYNAMIC"],
                "additionalProperties": [],
            }
            resp = self._request("POST", "/crm/v3/lists/search", json=body)
            data = resp.json()
            batch = [
                {
                    "id": item.get("listId") or item.get("id"),
                    "name": item.get("name", ""),
                    "size": item.get("additionalProperties", {}).get("hs_list_size")
                    or item.get("metaData", {}).get("size"),
                    "processing_type": item.get("processingType") or item.get("listType"),
                }
                for item in data.get("lists", [])
            ]
            out.extend(batch)
            if not batch or len(batch) < page_size:
                break
            offset += page_size
        return out[:limit]

    def fetch_contacts(
        self,
        *,
        list_id: int | None = None,
        filters: dict[str, str] | None = None,
        properties: Iterable[str] | None = None,
        limit: int = 100,
    ) -> list[Contact]:
        props = list(properties) if properties else list(DEFAULT_CONTACT_PROPERTIES)
        if list_id is not None:
            return self._fetch_from_list(list_id, props, limit)
        return self._search(filters or {}, props, limit)

    def _fetch_from_list(
        self, list_id: int, properties: list[str], limit: int
    ) -> list[Contact]:
        out: list[Contact] = []
        after: str | None = None
        remaining = limit
        while remaining > 0:
            page_size = min(100, remaining)
            params: dict[str, Any] = {
                "limit": page_size,
                "properties": ",".join(properties),
            }
            if after:
                params["after"] = after
            resp = self._request(
                "GET", f"/crm/v3/lists/{list_id}/memberships", params=params
            )
            data = resp.json()
            ids = [str(m["recordId"]) for m in data.get("results", [])]
            if ids:
                out.extend(self._batch_read_contacts(ids, properties))
            remaining -= len(ids)
            paging = (data.get("paging") or {}).get("next") or {}
            after = paging.get("after")
            if not after:
                break
        return out

    def _batch_read_contacts(
        self, ids: list[str], properties: list[str]
    ) -> list[Contact]:
        payload = {
            "properties": properties,
            "inputs": [{"id": i} for i in ids],
        }
        resp = self._request("POST", "/crm/v3/objects/contacts/batch/read", json=payload)
        return [Contact.from_api(r) for r in resp.json().get("results", [])]

    def _search(
        self, filters: dict[str, str], properties: list[str], limit: int
    ) -> list[Contact]:
        if not filters:
            raise HubSpotError("Ange minst ett filter eller ett list_id.")
        hs_filters = [
            {"propertyName": k, "operator": "EQ", "value": v} for k, v in filters.items()
        ]
        out: list[Contact] = []
        after: str | None = None
        remaining = limit
        while remaining > 0:
            body: dict[str, Any] = {
                "filterGroups": [{"filters": hs_filters}],
                "properties": properties,
                "limit": min(100, remaining),
            }
            if after:
                body["after"] = after
            resp = self._request("POST", "/crm/v3/objects/contacts/search", json=body)
            data = resp.json()
            batch = [Contact.from_api(r) for r in data.get("results", [])]
            out.extend(batch)
            remaining -= len(batch)
            after = (data.get("paging") or {}).get("next", {}).get("after")
            if not after or not batch:
                break
        return out

    def update_contact_property(
        self, contact_id: str, properties: dict[str, str]
    ) -> None:
        self._request(
            "PATCH",
            f"/crm/v3/objects/contacts/{contact_id}",
            json={"properties": properties},
        )

    def log_email_engagement(
        self,
        *,
        contact_id: str,
        subject: str,
        html_body: str | None,
        text_body: str | None,
        from_address: str,
        to_address: str,
        gmail_message_id: str | None,
        timestamp: datetime | None = None,
    ) -> str:
        ts = timestamp or datetime.now(timezone.utc)
        body_preview = (text_body or html_body or "")[:2000]
        properties = {
            "hs_timestamp": int(ts.timestamp() * 1000),
            "hs_email_direction": "EMAIL",
            "hs_email_status": "SENT",
            "hs_email_subject": subject,
            "hs_email_html": html_body or "",
            "hs_email_text": body_preview,
            "hs_email_headers": _headers_json(from_address, to_address, gmail_message_id),
        }
        payload = {
            "properties": properties,
            "associations": [
                {
                    "to": {"id": contact_id},
                    "types": [
                        {
                            "associationCategory": "HUBSPOT_DEFINED",
                            "associationTypeId": 198,
                        }
                    ],
                }
            ],
        }
        resp = self._request("POST", "/crm/v3/objects/emails", json=payload)
        return str(resp.json().get("id", ""))


def _headers_json(from_address: str, to_address: str, message_id: str | None) -> str:
    import json

    headers = {"from": {"email": from_address}, "to": [{"email": to_address}]}
    if message_id:
        headers["messageId"] = message_id
    return json.dumps(headers)
