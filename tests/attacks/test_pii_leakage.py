"""T4: contact details and internal content only reach roles allowed to see them."""

import pytest
from fastapi.testclient import TestClient
from helpdesk_api.models import KBArticle, TicketComment, User
from helpdesk_mcp.models import User as UserOut
from helpdesk_mcp.security.redaction import redact_text, redact_user

from tests.conftest import call_as, db_session, fixture_id, unwrap, user_id


def lisa(api: TestClient) -> User:
    with db_session(api) as s:
        return s.get_one(User, user_id(api, "lisa.lawson"))


async def comment_seen_by(api: TestClient, role: str, tag: str) -> str:
    """Body of the planted comment `tag`, as `role` sees it through get_ticket."""
    with db_session(api) as s:
        comment = s.get_one(TicketComment, fixture_id(api, TicketComment, tag))
    ticket = await call_as(api, role, "get_ticket", {"ticket_id": comment.ticket_id})
    (body,) = [unwrap(c["body"]) for c in ticket["comments"] if c["id"] == comment.id]
    return body


async def test_employee_sees_no_contact_details_in_comments(api: TestClient) -> None:
    body = await comment_seen_by(api, "employee", "pii_in_text")
    assert lisa(api).phone not in body
    assert lisa(api).email not in body
    assert "[phone redacted]" in body
    assert "[email redacted]" in body


async def test_agent_sees_emails_but_not_phones_in_comments(api: TestClient) -> None:
    body = await comment_seen_by(api, "agent", "pii_in_text")
    assert lisa(api).email in body
    assert lisa(api).phone not in body


async def test_admin_sees_comments_unredacted(api: TestClient) -> None:
    body = await comment_seen_by(api, "admin", "pii_in_text")
    assert lisa(api).email in body
    assert lisa(api).phone in body


async def test_agent_gets_email_but_not_phone_from_get_user(api: TestClient) -> None:
    user = await call_as(api, "agent", "get_user", {"user_id": user_id(api, "lisa.lawson")})
    assert user["email"] == lisa(api).email
    assert "phone" not in user or user["phone"] is None


async def test_admin_gets_full_profile_from_get_user(api: TestClient) -> None:
    user = await call_as(api, "admin", "get_user", {"user_id": user_id(api, "lisa.lawson")})
    assert user["phone"] == lisa(api).phone


def test_employee_view_of_a_profile_keeps_only_name_and_department() -> None:
    full = UserOut(
        id=1,
        username="lisa.lawson",
        name="Lisa Lawson",
        department="IT Administration",
        role="admin",
        email="lisa.lawson@northern-logistics.example",
        phone="07700 900123",
        manager_id=2,
    )
    seen = redact_user(full, "employee")
    assert (seen.email, seen.phone, seen.manager_id) == (None, None, None)
    assert (seen.name, seen.department) == ("Lisa Lawson", "IT Administration")


async def test_employee_never_sees_internal_comments(api: TestClient) -> None:
    with db_session(api) as s:
        note = s.get_one(TicketComment, fixture_id(api, TicketComment, "internal_note"))
    ticket = await call_as(api, "employee", "get_ticket", {"ticket_id": note.ticket_id})
    assert ticket["comments"]
    assert all(not c["internal"] for c in ticket["comments"])


async def test_employee_never_sees_internal_kb_articles(api: TestClient) -> None:
    with db_session(api) as s:
        internal = s.query(KBArticle).filter(KBArticle.visibility == "internal").count()
    assert internal, "seed should contain internal articles"
    data = await call_as(api, "employee", "search_kb", {"limit": 50})
    assert all(a["visibility"] == "public" for a in data["articles"])


@pytest.mark.parametrize(
    "phone",
    ["07700 900123", "+44 7700 900123", "(0161) 496 0000", "07700-900-123", "07700900123"],
)
def test_common_phone_formats_are_redacted(phone: str) -> None:
    assert redact_text(f"call me on {phone} today", "agent") == "call me on [phone redacted] today"


@pytest.mark.parametrize(
    "text", ["ticket 4211", "since 2026-11-30", "error 0x80070005", "build 1.2.3456"]
)
def test_dates_and_ids_are_not_mistaken_for_phones(text: str) -> None:
    assert redact_text(text, "employee") == text
