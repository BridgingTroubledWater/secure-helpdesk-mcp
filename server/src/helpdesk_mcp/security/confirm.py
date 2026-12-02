"""Human confirmation for destructive tools, through MCP elicitation.

The question goes to the user via the client, not to the model, and the tool only
runs on an explicit yes. Clients without elicitation can't run these tools at all.
"""

from mcp.server.mcpserver import Elicit, ElicitationResult
from pydantic import BaseModel, Field

from helpdesk_mcp.security.auth import Denied
from helpdesk_mcp.state import AppContext, authorized


class Confirmation(BaseModel):
    confirm: bool = Field(description="Yes, go ahead")


def _ask(ctx: AppContext, tool: str, question: str) -> Elicit[Confirmation]:
    # Check the scope first, so nobody is asked to confirm something they can't do.
    authorized(ctx, tool)
    return Elicit(question, Confirmation)


def confirm_close(ctx: AppContext, ticket_id: int) -> Elicit[Confirmation]:
    return _ask(ctx, "close_ticket", f"Close ticket {ticket_id}?")


def confirm_delete(ctx: AppContext, ticket_id: int) -> Elicit[Confirmation]:
    return _ask(
        ctx, "delete_ticket", f"Permanently delete ticket {ticket_id}? This can't be undone."
    )


def require_yes(answer: ElicitationResult[Confirmation]) -> None:
    if answer.action != "accept" or not answer.data.confirm:
        raise Denied("not confirmed by the user")
