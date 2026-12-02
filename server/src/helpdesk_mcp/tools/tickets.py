from typing import Annotated

from mcp.server.mcpserver import ElicitationResult, MCPServer, Resolve
from mcp.types import ToolAnnotations

from helpdesk_mcp import present
from helpdesk_mcp.inputs import Body, Category, Id, Limit, Priority, Query, Status, Title
from helpdesk_mcp.models import Deleted, Ticket, TicketList, TicketSummary
from helpdesk_mcp.security.confirm import Confirmation, confirm_close, confirm_delete, require_yes
from helpdesk_mcp.state import AppContext, AppState, authorized

READ_ONLY = ToolAnnotations(read_only_hint=True, open_world_hint=False)
DESTRUCTIVE = ToolAnnotations(destructive_hint=True, open_world_hint=False)


def register(mcp: MCPServer[AppState]) -> None:
    @mcp.tool(annotations=READ_ONLY)
    async def search_tickets(
        ctx: AppContext,
        query: Query | None = None,
        status: Status | None = None,
        priority: Priority | None = None,
        category: Category | None = None,
        limit: Limit = 20,
    ) -> TicketList:
        """Search helpdesk tickets. Employees only see tickets they reported."""
        backend, me = authorized(ctx, "search_tickets")
        params = {
            "q": query,
            "status": status,
            "priority": priority,
            "category": category,
            "limit": limit,
        }
        data = await backend.request(me, "GET", "/tickets", params=params)
        return TicketList(
            tickets=[present.ticket_summary(TicketSummary.model_validate(t), me.role) for t in data]
        )

    @mcp.tool(annotations=READ_ONLY)
    async def get_ticket(ctx: AppContext, ticket_id: Id) -> Ticket:
        """Get a ticket with its comments."""
        backend, me = authorized(ctx, "get_ticket")
        data = await backend.request(me, "GET", f"/tickets/{ticket_id}")
        return present.ticket(Ticket.model_validate(data), me.role)

    @mcp.tool()
    async def create_ticket(
        ctx: AppContext,
        title: Title,
        description: Body,
        category: Category,
        priority: Priority = "medium",
    ) -> Ticket:
        """Open a new helpdesk ticket on behalf of the current user."""
        backend, me = authorized(ctx, "create_ticket")
        payload = {
            "title": title,
            "description": description,
            "category": category,
            "priority": priority,
        }
        data = await backend.request(me, "POST", "/tickets", json=payload)
        return present.ticket(Ticket.model_validate(data), me.role)

    @mcp.tool()
    async def add_comment(
        ctx: AppContext, ticket_id: Id, body: Body, internal: bool = False
    ) -> Ticket:
        """Add a comment to a ticket. Internal notes are only allowed for agents."""
        backend, me = authorized(ctx, "add_comment")
        payload = {"body": body, "internal": internal}
        await backend.request(me, "POST", f"/tickets/{ticket_id}/comments", json=payload)
        data = await backend.request(me, "GET", f"/tickets/{ticket_id}")
        return present.ticket(Ticket.model_validate(data), me.role)

    @mcp.tool()
    async def update_ticket_status(
        ctx: AppContext,
        ticket_id: Id,
        status: Status | None = None,
        assignee_id: Id | None = None,
    ) -> TicketSummary:
        """Change a ticket's status and/or assignee (agents and admins)."""
        backend, me = authorized(ctx, "update_ticket_status")
        payload: dict[str, str | int] = {}
        if status is not None:
            payload["status"] = status
        if assignee_id is not None:
            payload["assignee_id"] = assignee_id
        data = await backend.request(me, "PATCH", f"/tickets/{ticket_id}", json=payload)
        return present.ticket_summary(TicketSummary.model_validate(data), me.role)

    @mcp.tool(annotations=DESTRUCTIVE)
    async def close_ticket(
        ctx: AppContext,
        ticket_id: Id,
        answer: Annotated[ElicitationResult[Confirmation], Resolve(confirm_close)],
    ) -> TicketSummary:
        """Close a ticket (agents and admins). The user is asked to confirm."""
        backend, me = authorized(ctx, "close_ticket")
        require_yes(answer)
        data = await backend.request(me, "POST", f"/tickets/{ticket_id}/close")
        return present.ticket_summary(TicketSummary.model_validate(data), me.role)

    @mcp.tool(annotations=DESTRUCTIVE)
    async def delete_ticket(
        ctx: AppContext,
        ticket_id: Id,
        answer: Annotated[ElicitationResult[Confirmation], Resolve(confirm_delete)],
    ) -> Deleted:
        """Permanently delete a ticket (admins only). The user is asked to confirm."""
        backend, me = authorized(ctx, "delete_ticket")
        require_yes(answer)
        await backend.request(me, "DELETE", f"/tickets/{ticket_id}")
        return Deleted(id=ticket_id)
