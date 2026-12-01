"""Trust boundary between the MCP server and this API.

Only the MCP server may call the API. It proves that with a shared service token and
tells us who the acting user is via the X-User / X-User-Role headers. The end user's
own OAuth token never reaches this service.
"""

import hmac
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from helpdesk_api.config import Settings
from helpdesk_api.db import get_db
from helpdesk_api.enums import STAFF_ROLES, Role
from helpdesk_api.models import User


@dataclass(frozen=True)
class Identity:
    user_id: int
    username: str
    role: Role

    @property
    def is_staff(self) -> bool:
        return self.role in STAFF_ROLES


def require_service(
    request: Request,
    x_service_token: Annotated[str | None, Header()] = None,
) -> None:
    settings: Settings = request.app.state.settings
    expected = settings.service_token.get_secret_value().encode()
    if x_service_token is None or not hmac.compare_digest(x_service_token.encode(), expected):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid service credential")


def get_identity(
    db: Annotated[Session, Depends(get_db)],
    x_user: Annotated[str, Header(max_length=64)],
    x_user_role: Annotated[Role, Header()],
) -> Identity:
    user = db.scalar(select(User).where(User.username == x_user))
    if user is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "unknown user")
    return Identity(user_id=user.id, username=user.username, role=x_user_role)


def require_role(me: Identity, *roles: Role) -> None:
    if me.role not in roles:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "insufficient role")


CurrentUser = Annotated[Identity, Depends(get_identity)]
DbSession = Annotated[Session, Depends(get_db)]
