from __future__ import annotations

import json

import httpx
import pytest
import respx

from mailseq.providers.hubspot import (
    HUBSPOT_BASE,
    Contact,
    HubSpotClient,
    HubSpotError,
)


@pytest.fixture
def client() -> HubSpotClient:
    return HubSpotClient(token="pat-test-xyz")


@respx.mock
def test_fetch_contacts_by_list(client: HubSpotClient):
    respx.get(f"{HUBSPOT_BASE}/crm/v3/lists/42/memberships").mock(
        return_value=httpx.Response(
            200,
            json={
                "results": [{"recordId": "1"}, {"recordId": "2"}],
                "paging": {},
            },
        )
    )
    respx.post(f"{HUBSPOT_BASE}/crm/v3/objects/contacts/batch/read").mock(
        return_value=httpx.Response(
            200,
            json={
                "results": [
                    {
                        "id": "1",
                        "properties": {
                            "email": "a@example.com",
                            "firstname": "Ada",
                            "company": "AE",
                            "hs_email_optout": "false",
                        },
                    },
                    {
                        "id": "2",
                        "properties": {
                            "email": "b@example.com",
                            "firstname": "Bo",
                            "hs_email_optout": "true",
                        },
                    },
                ]
            },
        )
    )
    contacts = client.fetch_contacts(list_id=42, limit=10)
    assert [c.id for c in contacts] == ["1", "2"]
    assert contacts[0].email == "a@example.com"
    assert contacts[0].opted_out is False
    assert contacts[1].opted_out is True


@respx.mock
def test_fetch_contacts_by_search_filter(client: HubSpotClient):
    route = respx.post(f"{HUBSPOT_BASE}/crm/v3/objects/contacts/search").mock(
        return_value=httpx.Response(
            200,
            json={
                "results": [
                    {"id": "7", "properties": {"email": "lead@x.com", "firstname": "L"}}
                ]
            },
        )
    )
    got = client.fetch_contacts(filters={"lifecyclestage": "lead"}, limit=5)
    assert len(got) == 1
    assert got[0].id == "7"

    sent = json.loads(route.calls[0].request.content)
    assert sent["filterGroups"][0]["filters"] == [
        {"propertyName": "lifecyclestage", "operator": "EQ", "value": "lead"}
    ]


@respx.mock
def test_update_contact_property(client: HubSpotClient):
    route = respx.patch(f"{HUBSPOT_BASE}/crm/v3/objects/contacts/9").mock(
        return_value=httpx.Response(200, json={"id": "9"})
    )
    client.update_contact_property("9", {"mailseq_step": "followup"})
    sent = json.loads(route.calls[0].request.content)
    assert sent == {"properties": {"mailseq_step": "followup"}}


@respx.mock
def test_log_email_engagement(client: HubSpotClient):
    route = respx.post(f"{HUBSPOT_BASE}/crm/v3/objects/emails").mock(
        return_value=httpx.Response(201, json={"id": "eng-123"})
    )
    got_id = client.log_email_engagement(
        contact_id="9",
        subject="Hej",
        html_body=None,
        text_body="Body",
        from_address="me@example.com",
        to_address="you@example.com",
        gmail_message_id="msg-1",
    )
    assert got_id == "eng-123"
    sent = json.loads(route.calls[0].request.content)
    assert sent["properties"]["hs_email_subject"] == "Hej"
    assert sent["properties"]["hs_email_status"] == "SENT"
    assert sent["associations"][0]["to"]["id"] == "9"


@respx.mock
def test_rate_limit_retries_then_succeeds(client: HubSpotClient):
    respx.post(f"{HUBSPOT_BASE}/crm/v3/objects/contacts/search").mock(
        side_effect=[
            httpx.Response(429, json={"message": "rate"}),
            httpx.Response(
                200,
                json={"results": [{"id": "1", "properties": {"email": "x@x.com"}}]},
            ),
        ]
    )
    got = client.fetch_contacts(filters={"x": "y"}, limit=1)
    assert got[0].id == "1"


@respx.mock
def test_4xx_surfaces_as_error(client: HubSpotClient):
    respx.post(f"{HUBSPOT_BASE}/crm/v3/objects/contacts/search").mock(
        return_value=httpx.Response(400, text="bad filter")
    )
    with pytest.raises(HubSpotError):
        client.fetch_contacts(filters={"x": "y"}, limit=1)


def test_contact_from_api_truthy_variants():
    c = Contact.from_api(
        {"id": "1", "properties": {"hs_email_optout": True, "email": "a@b.c"}}
    )
    assert c.opted_out is True
    c2 = Contact.from_api({"id": "1", "properties": {"hs_email_optout": "TRUE"}})
    assert c2.opted_out is True
    c3 = Contact.from_api({"id": "1", "properties": {}})
    assert c3.opted_out is False


@respx.mock
def test_list_contact_lists_returns_name_and_id(client: HubSpotClient):
    respx.post(f"{HUBSPOT_BASE}/crm/v3/lists/search").mock(
        return_value=httpx.Response(
            200,
            json={
                "lists": [
                    {
                        "listId": "42",
                        "name": "Hot leads",
                        "processingType": "DYNAMIC",
                        "additionalProperties": {"hs_list_size": 17},
                    },
                    {
                        "listId": "77",
                        "name": "Nyhetsbrev",
                        "processingType": "MANUAL",
                        "additionalProperties": {"hs_list_size": 240},
                    },
                ]
            },
        )
    )
    got = client.list_contact_lists(limit=50)
    assert len(got) == 2
    assert got[0] == {
        "id": "42",
        "name": "Hot leads",
        "size": 17,
        "processing_type": "DYNAMIC",
    }
    assert got[1]["name"] == "Nyhetsbrev"
    assert got[1]["size"] == 240
