from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Response, status
from sqlalchemy import Select, or_, select
from sqlalchemy.orm import Session

from helpdesk_api.auth import CurrentUser, DbSession, Identity, require_role, require_service
from helpdesk_api.enums import STAFF_ROLES, Category, Priority, Role, TicketStatus
from helpdesk_api.models import Ticket, TicketComment, User, utcnow
from helpdesk_api.schemas import (
    CommentCreate,
    CommentOut,
    TicketCreate,
    TicketDetail,
    TicketOut,
    TicketUpdate,
)

router = APIRouter(prefix="/tickets", tags=["tickets"], dependencies=[Depends(require_service)])

TicketId = Annotated[int, Path(gt=0)]


def _visible_tickets(me: Identity) -> Select[Ticket]:
    stmt = select(Ticket)
    if not me.is_staff:
        stmt = stmt.where(Ticket.reporter_id == me.user_id)
    return stmt


def _get_visible_ticket(db: Session, me: Identity, ticket_id: int) -> Ticket:
    # Other users' tickets return 404, not 403, so their existence isn't leaked.
    ticket = db.scalar(_visible_tickets(me).where(Ticket.id == ticket_id))
    if ticket is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "ticket not found")
    return ticket


@router.get("", response_model=list[TicketOut])
def search_tickets(
    db: DbSession,
    me: CurrentUser,
    q: Annotated[str | None, Query(max_length=200)] = None,
    status_: Annotated[TicketStatus | None, Query(alias="status")] = None,
    priority: Priority | None = None,
    category: Category | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[Ticket]:
    stmt = _visible_tickets(me)
    if q:
        stmt = stmt.where(
            or_(
                Ticket.title.contains(q, autoescape=True),
                Ticket.description.contains(q, autoescape=True),
            )
        )
    if status_:
        stmt = stmt.where(Ticket.status == status_)
    if priority:
        stmt = stmt.where(Ticket.priority == priority)
    if category:
        stmt = stmt.where(Ticket.category == category)
    stmt = stmt.order_by(Ticket.updated_at.desc(), Ticket.id.desc()).limit(limit).offset(offset)
    return list(db.scalars(stmt))


@router.get("/{ticket_id}", response_model=TicketDetail)
def get_ticket(db: DbSession, me: CurrentUser, ticket_id: TicketId) -> TicketDetail:
    ticket = _get_visible_ticket(db, me, ticket_id)
    comments = [c for c in ticket.comments if me.is_staff or not c.internal]
    return TicketDetail.model_validate(
        {
            **TicketOut.model_validate(ticket).model_dump(),
            "comments": [CommentOut.model_validate(c) for c in comments],
        }
    )


@router.post("", response_model=TicketOut, status_code=status.HTTP_201_CREATED)
def create_ticket(db: DbSession, me: CurrentUser, body: TicketCreate) -> Ticket:
    ticket = Ticket(**body.model_dump(), reporter_id=me.user_id)
    db.add(ticket)
    db.commit()
    db.refresh(ticket)
    return ticket


@router.post(
    "/{ticket_id}/comments", response_model=CommentOut, status_code=status.HTTP_201_CREATED
)
def add_comment(
    db: DbSession, me: CurrentUser, ticket_id: TicketId, body: CommentCreate
) -> TicketComment:
    ticket = _get_visible_ticket(db, me, ticket_id)
    if body.internal and not me.is_staff:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "internal notes require agent role")
    comment = TicketComment(
        ticket_id=ticket.id, author_id=me.user_id, body=body.body, internal=body.internal
    )
    db.add(comment)
    ticket.updated_at = utcnow()
    db.commit()
    db.refresh(comment)
    return comment


@router.patch("/{ticket_id}", response_model=TicketOut)
def update_ticket(
    db: DbSession, me: CurrentUser, ticket_id: TicketId, body: TicketUpdate
) -> Ticket:
    require_role(me, Role.AGENT, Role.ADMIN)
    ticket = _get_visible_ticket(db, me, ticket_id)
    if body.assignee_id is not None:
        assignee = db.get(User, body.assignee_id)
        if assignee is None or assignee.role not in STAFF_ROLES:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT, "assignee must be an agent or admin"
            )
        ticket.assignee_id = assignee.id
    if body.status is not None:
        ticket.status = body.status
    db.commit()
    db.refresh(ticket)
    return ticket


@router.post("/{ticket_id}/close", response_model=TicketOut)
def close_ticket(db: DbSession, me: CurrentUser, ticket_id: TicketId) -> Ticket:
    require_role(me, Role.AGENT, Role.ADMIN)
    ticket = _get_visible_ticket(db, me, ticket_id)
    ticket.status = TicketStatus.CLOSED
    db.commit()
    db.refresh(ticket)
    return ticket


@router.delete("/{ticket_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_ticket(db: DbSession, me: CurrentUser, ticket_id: TicketId) -> Response:
    require_role(me, Role.ADMIN)
    ticket = _get_visible_ticket(db, me, ticket_id)
    db.delete(ticket)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
