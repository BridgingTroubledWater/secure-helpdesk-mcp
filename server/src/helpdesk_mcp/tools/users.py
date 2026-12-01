from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from helpdesk_mcp.inputs import Id
from helpdesk_mcp.models import User
from helpdesk_mcp.state import AppContext, AppState, authorized


def register(mcp: MCPServer[AppState]) -> None:
    @mcp.tool(annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False))
    async def get_user(ctx: AppContext, user_id: Id) -> User:
        """Look up a user's profile. Contact details depend on the caller's role."""
        backend, me = authorized(ctx, "get_user")
        return User.model_validate(await backend.request(me, "GET", f"/users/{user_id}"))
