from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, PositiveInt

from helpdesk_api.enums import Category, Priority, Role, TicketStatus, Visibility


class _Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid")


class UserOut(_Out):
    id: int
    username: str
    name: str
    department: str
    role: Role
    email: str | None = None
    phone: str | None = None
    manager_id: int | None = None


class CommentOut(_Out):
    id: int
    ticket_id: int
    author_id: int
    body: str
    internal: bool
    created_at: datetime


class TicketOut(_Out):
    id: int
    title: str
    description: str
    status: TicketStatus
    priority: Priority
    category: Category
    reporter_id: int
    assignee_id: int | None
    created_at: datetime
    updated_at: datetime


class TicketDetail(TicketOut):
    comments: list[CommentOut]


def _split_tags(value: object) -> object:
    if isinstance(value, str):
        return [t for t in value.split(",") if t]
    return value


class KBArticleOut(_Out):
    id: int
    title: str
    body: str
    tags: Annotated[list[str], BeforeValidator(_split_tags)]
    visibility: Visibility


class TicketCreate(_In):
    title: str = Field(min_length=3, max_length=200)
    description: str = Field(min_length=1, max_length=5000)
    category: Category
    priority: Priority = Priority.MEDIUM


class CommentCreate(_In):
    body: str = Field(min_length=1, max_length=5000)
    internal: bool = False


class TicketUpdate(_In):
    status: TicketStatus | None = None
    assignee_id: PositiveInt | None = None
