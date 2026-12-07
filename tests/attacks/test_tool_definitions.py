"""T7: tool definitions can't change without a reviewed diff.

The snapshot holds every tool's name, description, input schema and annotations.
After a deliberate change, regenerate it with:

    uv run python -m tests.attacks.test_tool_definitions
"""

import asyncio
import json
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from tests.conftest import make_api, mcp_as

SNAPSHOT = Path(__file__).with_name("tool_definitions.json")


async def current_definitions(api: TestClient) -> list[dict[str, Any]]:
    async with mcp_as(api, "admin") as client:
        tools = (await client.list_tools()).tools
    return [
        tool.model_dump(
            mode="json",
            include={"name", "description", "input_schema", "annotations"},
            exclude_none=True,
        )
        for tool in sorted(tools, key=lambda t: t.name)
    ]


async def test_tool_definitions_match_the_reviewed_snapshot(api: TestClient) -> None:
    assert await current_definitions(api) == json.loads(SNAPSHOT.read_text())


async def test_tool_list_is_the_same_for_every_role(api: TestClient) -> None:
    # Tools aren't hidden or reshaped per caller, so what was reviewed is what everyone gets.
    async with mcp_as(api, "employee") as client:
        names = sorted(t.name for t in (await client.list_tools()).tools)
    assert names == [t["name"] for t in json.loads(SNAPSHOT.read_text())]


async def _write_snapshot() -> None:
    with make_api() as api:
        definitions = await current_definitions(api)
    SNAPSHOT.write_text(json.dumps(definitions, indent=2) + "\n")


if __name__ == "__main__":
    asyncio.run(_write_snapshot())
