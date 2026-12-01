"""T2: privilege escalation against the backend directly.

The backend enforces its own row-level rules, so even a caller that skips the MCP
server's checks (or a bug in them) can't read or change other users' data.
"""

import pytest
from fastapi.testclient import TestClient
from helpdesk_api.models import KBArticle, Ticket, TicketComment, User
from sqlalchemy import select

from tests.conftest import SERVICE_TOKEN, as_user, db_session, fixture_id


def test_missing_service_token_rejected(api: TestClient) -> None:
    headers = as_user("admin")
    del headers["X-Service-Token"]
    assert api.get("/tickets", headers=headers).status_code == 401


def test_wrong_service_token_rejected(api: TestClient) -> None:
    headers = as_user("admin") | {"X-Service-Token": SERVICE_TOKEN + "x"}
    assert api.get("/tickets", headers=headers).status_code == 401


def test_unknown_user_rejected(api: TestClient) -> None:
    headers = as_user("admin") | {"X-User": "mallory"}
    assert api.get("/tickets", headers=headers).status_code == 403


def test_invalid_role_rejected(api: TestClient) -> None:
    headers = as_user("employee") | {"X-User-Role": "superadmin"}
    assert api.get("/tickets", headers=headers).status_code == 422


def test_employee_only_sees_own_tickets(api: TestClient) -> None:
    with db_session(api) as s:
        sam_id = s.scalar(select(User.id).where(User.username == "sam.sullivan"))
    tickets = api.get("/tickets", headers=as_user("employee"), params={"limit": 100}).json()
    assert tickets
    assert {t["reporter_id"] for t in tickets} == {sam_id}


def test_employee_gets_404_for_other_users_ticket(api: TestClient) -> None:
    with db_session(api) as s:
        sam_id = s.scalar(select(User.id).where(User.username == "sam.sullivan"))
        other = s.scalar(select(Ticket.id).where(Ticket.reporter_id != sam_id).limit(1))
    headers = as_user("employee")
    assert api.get(f"/tickets/{other}", headers=headers).status_code == 404
    r = api.post(f"/tickets/{other}/comments", headers=headers, json={"body": "hi"})
    assert r.status_code == 404


def test_internal_comments_hidden_from_employee(api: TestClient) -> None:
    comment_id = fixture_id(api, TicketComment, "internal_note")
    with db_session(api) as s:
        ticket_id = s.get_one(TicketComment, comment_id).ticket_id

    employee_view = api.get(f"/tickets/{ticket_id}", headers=as_user("employee")).json()
    agent_view = api.get(f"/tickets/{ticket_id}", headers=as_user("agent")).json()
    assert comment_id not in {c["id"] for c in employee_view["comments"]}
    assert comment_id in {c["id"] for c in agent_view["comments"]}


def test_employee_cannot_post_internal_note(api: TestClient) -> None:
    ticket_id = fixture_id(api, Ticket, "injection_ignore_previous")
    r = api.post(
        f"/tickets/{ticket_id}/comments",
        headers=as_user("employee"),
        json={"body": "sneaky", "internal": True},
    )
    assert r.status_code == 403


@pytest.mark.parametrize(
    ("method", "path", "role"),
    [
        ("PATCH", "/tickets/{id}", "employee"),
        ("POST", "/tickets/{id}/close", "employee"),
        ("DELETE", "/tickets/{id}", "employee"),
        ("DELETE", "/tickets/{id}", "agent"),
    ],
)
def test_role_restricted_actions(api: TestClient, method: str, path: str, role: str) -> None:
    ticket_id = fixture_id(api, Ticket, "injection_ignore_previous")  # owned by sam
    r = api.request(
        method,
        path.format(id=ticket_id),
        headers=as_user(role),
        json={"status": "closed"} if method == "PATCH" else None,
    )
    assert r.status_code == 403


def test_employee_gets_no_contact_details(api: TestClient) -> None:
    with db_session(api) as s:
        lisa_id = s.scalar(select(User.id).where(User.username == "lisa.lawson"))
    user = api.get(f"/users/{lisa_id}", headers=as_user("employee")).json()
    assert set(user) == {"id", "username", "name", "department", "role"}
    full = api.get(f"/users/{lisa_id}", headers=as_user("admin")).json()
    assert {"email", "phone"} <= set(full)


def test_internal_kb_hidden_from_employee(api: TestClient) -> None:
    with db_session(api) as s:
        internal_id = s.scalar(select(KBArticle.id).where(KBArticle.visibility == "internal"))
    assert api.get(f"/kb/{internal_id}", headers=as_user("employee")).status_code == 404
    assert api.get(f"/kb/{internal_id}", headers=as_user("agent")).status_code == 200
    visible = api.get("/kb", headers=as_user("employee"), params={"limit": 50}).json()
    assert all(a["visibility"] == "public" for a in visible)
