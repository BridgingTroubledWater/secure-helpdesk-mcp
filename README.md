# secure-helpdesk-mcp

An MCP server for an internal IT helpdesk that treats every tool call and every
piece of ticket content as untrusted.

Work in progress. The server runs over stdio for local development, or over
Streamable HTTP behind Keycloak as an OAuth resource server. The hardening features
are next.

## Running it with Docker

You need Docker with the compose plugin.

```bash
cp .env.example .env
docker compose up --build
```

This starts Keycloak on port 8080, the MCP server on port 8000 (`/mcp`) and the mock
helpdesk API, which is only reachable from the MCP server. Keycloak imports the
`helpdesk` realm from `keycloak/realm-helpdesk.json` with three demo users, all with
the password `demo-password`: `sam.sullivan` (employee), `melinda.morgan` (agent)
and `lisa.lawson` (admin).

MCP clients log in through the public `helpdesk-mcp-client` client. For quick tests
from a shell there is a separate `helpdesk-dev-cli` client that allows the password
grant:

```bash
curl -s http://localhost:8080/realms/helpdesk/protocol/openid-connect/token \
  -d grant_type=password -d client_id=helpdesk-dev-cli \
  -d username=sam.sullivan -d password=demo-password
```

The server only accepts tokens whose audience is `http://localhost:8000/mcp`. An
audience mapper in the realm adds it, so if you change the server's URL, change it
there too.

## Running it locally

You need [uv](https://docs.astral.sh/uv/) and Python 3.12+.

```bash
uv sync
cp .env.example .env
```

Start the mock helpdesk API (it creates and seeds `helpdesk.db` on first start):

```bash
uv run uvicorn helpdesk_api.main:create_app --factory --port 8001
```

Then open the MCP server in the [MCP Inspector](https://github.com/modelcontextprotocol/inspector):

```bash
npx @modelcontextprotocol/inspector uv run helpdesk-mcp
```

Over stdio there is no login: the server acts as the fixed user in
`HELPDESK_MCP_DEV_IDENTITY` (for example `sam.sullivan:employee`). Swap in
`melinda.morgan:agent` or `lisa.lawson:admin` to see what the other roles can do.

### Claude Desktop

Add this to `claude_desktop_config.json`, with your own path:

```json
{
  "mcpServers": {
    "helpdesk": {
      "command": "uv",
      "args": ["run", "--directory", "/path/to/secure-helpdesk-mcp", "helpdesk-mcp"],
      "env": {
        "HELPDESK_MCP_SERVICE_TOKEN": "change-me-demo-service-token",
        "HELPDESK_MCP_DEV_IDENTITY": "sam.sullivan:employee"
      }
    }
  }
}
```

## Tests

```bash
uv run pytest
```

`tests/attacks/` holds the security tests: forged and expired tokens, scope
escalation, malformed input, prompt injection planted in tickets and KB articles,
leaking contact details, unconfirmed deletes, rate limits, and direct attempts
against the backend's own access rules. The tests in `tests/integration/test_compose.py` run against the compose stack
with real Keycloak tokens and are skipped when it isn't running.

## License

MIT
