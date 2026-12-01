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
