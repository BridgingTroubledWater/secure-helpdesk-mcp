# Decisions

A short log of choices and deviations from the original plan.

## 2026-12-01: One uv workspace for backend and server

The mock API and the MCP server are separate packages (`backend/`, `server/`) in a
single uv workspace. They ship as separate containers, but sharing one lockfile and one
set of lint/type/test settings keeps the tooling simple.

## 2026-12-01: MCP Python SDK 2.x

Pinned `mcp>=2,<3` (2.3.0 at the time of writing). v2 renamed the main server class
to `MCPServer`, so most v1 tutorials don't apply directly.

## 2026-12-01: Backend identifies users by username

The plan's user model has no username field, but the demo users are referred to by
username (and Keycloak will hand us one). So `User` got a unique `username` column, and
the MCP server passes it in the `X-User` header along with `X-User-Role`. The backend
only trusts these headers when the request also carries the shared service token.

## 2026-12-01: Row-level rules in the backend from the start

The plan puts backend row-level rules in Phase 2. They turned out to be a few lines
each, so they're in Phase 1 already, with tests in `tests/attacks/`. Tickets that belong
to someone else return 404 rather than 403 so their existence isn't leaked.

## 2026-12-01: Fake contact data from reserved ranges

Seed phone numbers use Ofcom's drama range (07700 900xxx) and emails use the reserved
`.example` domain, so the fake data can never point at a real person.

## 2026-12-01: Reject unknown tool arguments

The SDK quietly drops arguments a tool doesn't declare. That's convenient, but it also
hides mistakes and anything an injected instruction tries to slip in. `HelpdeskServer`
overrides `call_tool` and rejects unknown argument names with a clear error.

## 2026-12-01: Explicit scope check in every tool

Each tool starts with `authorized(ctx, "<tool name>")`, which looks up the required
scope in `security/scopes.py`. I considered a decorator that wraps tools
automatically, but it would have to fake the function signature the SDK reads to
build the input schema. The explicit call is easier to follow, and a parametrized
test calls every registered tool without credentials, so a missing check fails CI.

## 2026-12-01: Tool tests run against the real backend in-process

Instead of mocking the backend for every tool test, the MCP server talks to the actual
FastAPI app through httpx's ASGI transport. No network, still fast, and it exercises
the real row-level rules. The backend client's error handling is unit tested with a
mock transport, and one integration test runs the server as a real stdio subprocess
against a backend on a local port.

## 2026-12-01: Timestamps are always sent with a timezone

The MCP Inspector rejected the first tool output because naive timestamps don't match
the `date-time` format in the output schema. The backend now marks its (UTC)
timestamps explicitly, and the server's output models only accept aware datetimes.

## 2026-12-02: Token checks live in our own verifier, on top of the SDK

The SDK handles the bearer middleware, the 401 with `WWW-Authenticate` and the
protected resource metadata endpoint, but leaves verifying the token to us. The
verifier uses PyJWT and only accepts RS256, the configured issuer, and this
server's own URL as the audience. Keys are fetched from the JWKS URL with httpx
and refetched when an unknown `kid` shows up, at most once a minute.

The JWKS URL is a separate setting because inside Docker the server reaches
Keycloak under a different host name than the one in the token's `iss`.

## 2026-12-02: Scopes are capped by role

The caller's scopes are the token's scopes intersected with what their role allows.
A misconfigured realm can't hand an employee `admin:tickets`, and the backend's own
role checks stay in place behind that.

## 2026-12-02: Roles decide, scopes narrow

Keycloak puts every default client scope into the token, whatever the user's roles,
so the token's scopes say what the user let the client do, not what the user may do.
The server allows the intersection of the two. A client that asks for fewer scopes
gets less; it never gets more than the role allows.

## 2026-12-02: A separate Keycloak client for the password grant

OAuth 2.1 drops the password grant, so the client MCP apps use only allows the
authorization code flow with PKCE. Scripts and the compose integration tests use a
second client, `helpdesk-dev-cli`, which exists only for this demo setup.

## 2026-12-02: Output goes through one place

Every bit of user-written text a tool returns (ticket titles, descriptions, comments,
KB articles) passes through `present.py`. It first redacts contact details the
caller's role may not see, then runs the injection heuristics and wraps the text in
`<untrusted_content>` tags. Hits end up in a `security_flags` list on the item,
as `source:flag`, so a client can see exactly which field looked suspicious.

The wrapper drops zero-width characters before escaping anything that looks like
its own tags, otherwise `</untrusted​_content>` would slip past the escape. This is
the one place where text is changed rather than just flagged, and the flag still
records it.

## 2026-12-02: Destructive tools ask the user through elicitation, with no token fallback

`close_ticket` and `delete_ticket` ask "Close ticket N?" through MCP elicitation,
using the SDK's `Resolve`/`Elicit` helpers. On the 2026-07-28 protocol that becomes
an `InputRequiredResult`, and the client retries with the user's answer and a sealed
`requestState`. The SDK binds that state to the tool, a hash of the arguments and the
caller, and we give it a two-minute lifetime, so a yes for ticket 3 can't delete
ticket 4 and can't be used by someone else.

The plan had a confirmation-token flow as a fallback for clients without
elicitation. I left it out: with a token, the model can confirm its own action, which
is the thing this is meant to prevent. Clients without elicitation get an error
instead.

The state isn't strictly single-use: within the two minutes, replaying the same yes
repeats the same action on the same ticket. For close and delete that changes nothing
the second time, so I didn't add a nonce store for it.

The scope check runs before the question, so an agent is never asked to confirm a
delete they aren't allowed to do anyway.

## 2026-12-02: Rate limits and audit log live in `call_tool`

Every tool call goes through one override that resolves the caller, takes a token
from their bucket (60 reads, 20 writes, 5 destructive calls a minute) and writes one
JSON audit line when the call ends. Buckets are in memory, which is fine for one
instance; several would need a shared store. The audit line has the sanitised
arguments: ticket and comment bodies only as a length, other strings redacted and cut
to 50 characters.

## 2026-12-02: Secret scanning with gitleaks from its container image

CI runs gitleaks over the full history with the official image rather than the
GitHub Action, which needs a license key for organisation accounts. The demo values
in the repo don't trip it, so there's no allowlist.

## 2026-12-04: The resource metadata lists our scopes

Clients read `scopes_supported` from the protected resource metadata to know what to
ask for. The SDK only fills it from `required_scopes`, and setting that would make
every token carry every scope, which locks out employees. The server now swaps the
SDK's metadata route for one that lists all tool scopes without requiring them.
