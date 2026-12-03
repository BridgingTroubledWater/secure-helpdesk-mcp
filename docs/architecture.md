# Architecture

Three services run in Docker: Keycloak, the MCP server and a mock helpdesk API. Only
Keycloak (port 8080) and the MCP server (port 8000) are published. The helpdesk API
is reachable only from the MCP server.

```mermaid
flowchart LR
    client["MCP client<br/>(Inspector, Claude Desktop)"]
    kc["Keycloak<br/>realm: helpdesk"]
    mcp["MCP server<br/>/mcp"]
    api["Helpdesk API<br/>FastAPI + SQLite"]

    client -- "1. log in (code + PKCE)" --> kc
    client -- "2. tool call + access token" --> mcp
    mcp -- "JWKS" --> kc
    mcp -- "3. service token +<br/>X-User / X-User-Role" --> api
```

The MCP server is an OAuth resource server. It never issues tokens. A client that
calls `/mcp` without a token gets a 401 pointing at
`/.well-known/oauth-protected-resource/mcp`, which names Keycloak as the
authorization server.

## What happens on a tool call

```mermaid
sequenceDiagram
    participant C as MCP client
    participant S as MCP server
    participant B as Helpdesk API

    C->>S: tools/call delete_ticket {ticket_id: 3} + Bearer token
    Note over S: Host/Origin check, token verified (JWKS, iss, aud, exp)
    Note over S: unknown arguments rejected, rate limit taken
    Note over S: scope check: admin:tickets
    S-->>C: input required: "Permanently delete ticket 3?"
    C->>C: user answers yes
    C->>S: same call + answer + sealed requestState
    Note over S: state checked: same tool, args, user, not expired
    S->>B: DELETE /tickets/3 (service token, X-User, X-User-Role)
    Note over B: own role and row-level checks
    B-->>S: 204
    S-->>C: {id: 3, deleted: true}
    Note over S: one audit line: user, tool, sanitised args, outcome, latency
```

Most tools skip the confirmation round. Read tools pass their output through
`present.py` on the way back: contact details the caller's role may not see are
redacted, and every piece of user-written text is checked for injection patterns
and wrapped in `<untrusted_content>` tags.

## Where things live

```
server/src/helpdesk_mcp/
  app.py               server setup; call_tool runs the per-call checks and the audit line
  config.py            settings from HELPDESK_MCP_* environment variables
  state.py             resolves the caller (dev identity on stdio, token on HTTP)
  present.py           redaction and wrapping of tool output
  audit.py             the audit log line
  tools/               the nine tools
  security/
    tokens.py          JWT verification against the JWKS
    auth.py            identity from the token, scope checks
    scopes.py          which scope each tool needs, which role grants it
    confirm.py         elicitation for close and delete
    ratelimit.py       per-user token buckets
    redaction.py       role-aware PII redaction
    injection.py       injection heuristics
    untrusted.py       the untrusted_content wrapper
backend/src/helpdesk_api/  mock helpdesk API with seed data and planted attacks
keycloak/              realm export imported on startup
tests/attacks/         one file per threat in THREAT_MODEL.md
```

## Local development

Over stdio there is no login. The server acts as the user in
`HELPDESK_MCP_DEV_IDENTITY`, and prints a warning saying so at startup. The setting
is refused when the transport is HTTP.
