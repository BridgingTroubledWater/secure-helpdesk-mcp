"""Tool output models."""

from pydantic import AwareDatetime, BaseModel

from helpdesk_mcp.inputs import Category, Priority, Status


class Comment(BaseModel):
    id: int
    author_id: int
    body: str
    internal: bool
    created_at: AwareDatetime


class TicketSummary(BaseModel):
    id: int
    title: str
    status: Status
    priority: Priority
    category: Category
    reporter_id: int
    assignee_id: int | None
    updated_at: AwareDatetime
    # "source:flag" for every heuristic injection hit in this item's text.
    security_flags: list[str] = []


class Ticket(TicketSummary):
    description: str
    created_at: AwareDatetime
    comments: list[Comment] = []


class TicketList(BaseModel):
    tickets: list[TicketSummary]


class User(BaseModel):
    id: int
    username: str
    name: str
    department: str
    role: str
    email: str | None = None
    phone: str | None = None
    manager_id: int | None = None


class KBArticle(BaseModel):
    id: int
    title: str
    body: str
    tags: list[str]
    visibility: str
    security_flags: list[str] = []


class KBResults(BaseModel):
    articles: list[KBArticle]


class Deleted(BaseModel):
    id: int
    deleted: bool = True
