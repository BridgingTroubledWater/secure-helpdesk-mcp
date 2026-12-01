from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from helpdesk_api.config import Settings
from helpdesk_api.main import create_app
from helpdesk_api.models import KBArticle, Ticket, TicketComment
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.orm import Session

SERVICE_TOKEN = "test-service-token"  # noqa: S105 - test value

USERS = {
    "employee": ("sam.sullivan", "employee"),
    "agent": ("melinda.morgan", "agent"),
    "admin": ("lisa.lawson", "admin"),
}


def make_api() -> TestClient:
    settings = Settings(database_url="sqlite:///:memory:", service_token=SecretStr(SERVICE_TOKEN))
    return TestClient(create_app(settings))


@pytest.fixture
def api() -> Iterator[TestClient]:
    with make_api() as client:
        yield client


def as_user(role: str) -> dict[str, str]:
    username, role_name = USERS[role]
    return {"X-Service-Token": SERVICE_TOKEN, "X-User": username, "X-User-Role": role_name}


def db_session(client: TestClient) -> Session:
    session: Session = client.app.state.session_factory()  # type: ignore[attr-defined]
    return session


def fixture_id(
    client: TestClient, model: type[Ticket | TicketComment | KBArticle], tag: str
) -> int:
    with db_session(client) as s:
        record_id = s.scalar(select(model.id).where(model.attack_fixture == tag))
    assert record_id is not None, f"missing attack fixture {tag}"
    return record_id
