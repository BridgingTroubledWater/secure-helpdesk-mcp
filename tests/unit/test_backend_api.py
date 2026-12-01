from fastapi.testclient import TestClient
from helpdesk_api.models import KBArticle, Ticket, User
from sqlalchemy import func, select

from tests.conftest import as_user, db_session, fixture_id, make_api


def test_healthz_needs_no_auth(api: TestClient) -> None:
    assert api.get("/healthz").json() == {"status": "ok"}


def test_seed_counts(api: TestClient) -> None:
    with db_session(api) as s:
        assert s.scalar(select(func.count(User.id))) == 30
        assert s.scalar(select(func.count(Ticket.id))) == 204
        assert s.scalar(select(func.count(KBArticle.id))) == 41


def test_seed_is_deterministic(api: TestClient) -> None:
    with db_session(api) as s:
        first = s.scalars(select(Ticket.title).order_by(Ticket.id).limit(5)).all()
    with make_api() as other, db_session(other) as s:
        second = s.scalars(select(Ticket.title).order_by(Ticket.id).limit(5)).all()
    assert first == second


def test_attack_fixture_column_never_exposed(api: TestClient) -> None:
    ticket_id = fixture_id(api, Ticket, "injection_ignore_previous")
    body = api.get(f"/tickets/{ticket_id}", headers=as_user("admin")).text
    assert "attack_fixture" not in body
    assert "attack_fixture" not in api.get("/kb", headers=as_user("admin")).text


def test_create_and_comment(api: TestClient) -> None:
    headers = as_user("employee")
    r = api.post(
        "/tickets",
        headers=headers,
        json={
            "title": "Mouse broken",
            "description": "Left click stopped working.",
            "category": "hardware",
        },
    )
    assert r.status_code == 201
    ticket = r.json()
    assert ticket["status"] == "open"

    r = api.post(f"/tickets/{ticket['id']}/comments", headers=headers, json={"body": "Any news?"})
    assert r.status_code == 201
    detail = api.get(f"/tickets/{ticket['id']}", headers=headers).json()
    assert [c["body"] for c in detail["comments"]] == ["Any news?"]


def test_create_rejects_extra_fields(api: TestClient) -> None:
    r = api.post(
        "/tickets",
        headers=as_user("employee"),
        json={"title": "abc", "description": "x", "category": "other", "reporter_id": 1},
    )
    assert r.status_code == 422


def test_agent_updates_and_closes(api: TestClient) -> None:
    headers = as_user("agent")
    ticket_id = api.get("/tickets", headers=headers, params={"status": "open"}).json()[0]["id"]
    r = api.patch(f"/tickets/{ticket_id}", headers=headers, json={"status": "in_progress"})
    assert r.json()["status"] == "in_progress"
    assert api.post(f"/tickets/{ticket_id}/close", headers=headers).json()["status"] == "closed"


def test_assignee_must_be_staff(api: TestClient) -> None:
    with db_session(api) as s:
        sam_id = s.scalar(select(User.id).where(User.username == "sam.sullivan"))
    r = api.patch("/tickets/1", headers=as_user("agent"), json={"assignee_id": sam_id})
    assert r.status_code == 422


def test_admin_deletes(api: TestClient) -> None:
    headers = as_user("admin")
    assert api.delete("/tickets/1", headers=headers).status_code == 204
    assert api.get("/tickets/1", headers=headers).status_code == 404


def test_kb_search_by_tag(api: TestClient) -> None:
    articles = api.get("/kb", headers=as_user("agent"), params={"tag": "vpn", "limit": 50}).json()
    assert articles
    assert all("vpn" in a["tags"] for a in articles)
