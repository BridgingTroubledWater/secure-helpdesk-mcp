# Decisions

A short log of choices and deviations from the original plan.

## 2026-12-01: One uv workspace for backend and server

The mock API and the MCP server are separate packages (`backend/`, `server/`) in a
single uv workspace. They ship as separate containers, but sharing one lockfile and one
set of lint/type/test settings keeps the tooling simple.

## 2026-12-01: MCP Python SDK 2.x

Pinned `mcp>=2,<3` (2.3.0 at the time of writing). v2 renamed the main server class
to `MCPServer`, so most v1 tutorials don't apply directly.
