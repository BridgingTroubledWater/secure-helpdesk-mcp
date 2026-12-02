from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from helpdesk_mcp import present
from helpdesk_mcp.inputs import Limit, Query
from helpdesk_mcp.models import KBArticle, KBResults
from helpdesk_mcp.state import AppContext, AppState, authorized


def register(mcp: MCPServer[AppState]) -> None:
    @mcp.tool(annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False))
    async def search_kb(
        ctx: AppContext, query: Query | None = None, limit: Limit = 10
    ) -> KBResults:
        """Search the IT knowledge base."""
        backend, me = authorized(ctx, "search_kb")
        data = await backend.request(me, "GET", "/kb", params={"q": query, "limit": limit})
        return KBResults(articles=[present.kb_article(KBArticle.model_validate(a)) for a in data])
