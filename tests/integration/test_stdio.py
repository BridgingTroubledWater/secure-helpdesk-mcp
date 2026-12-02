"""End to end: the MCP server as a stdio subprocess, talking HTTP to a live backend."""

import os
import socket
import sys
import threading
import time
from collections.abc import Iterator
from pathlib import Path

import pytest
import uvicorn
from helpdesk_api.config import Settings
from helpdesk_api.main import create_app
from mcp import Client, StdioServerParameters
from pydantic import SecretStr

from tests.conftest import SERVICE_TOKEN, unwrap


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port: int = s.getsockname()[1]
        return port


@pytest.fixture
def backend_url(tmp_path: Path) -> Iterator[str]:
    settings = Settings(
        database_url=f"sqlite:///{tmp_path / 'helpdesk.db'}",
        service_token=SecretStr(SERVICE_TOKEN),
    )
    port = _free_port()
    server = uvicorn.Server(
        uvicorn.Config(create_app(settings), host="127.0.0.1", port=port, log_level="warning")
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 10
    while not server.started:
        if time.monotonic() > deadline:
            raise RuntimeError("backend did not start")
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join(timeout=5)


async def test_tool_call_over_stdio(backend_url: str, tmp_path: Path) -> None:
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "helpdesk_mcp"],
        cwd=tmp_path,  # keep a developer's local .env out of the test
        env={
            "PATH": os.environ.get("PATH", ""),
            "HELPDESK_MCP_BACKEND_URL": backend_url,
            "HELPDESK_MCP_SERVICE_TOKEN": SERVICE_TOKEN,
            "HELPDESK_MCP_DEV_IDENTITY": "sam.sullivan:employee",
        },
    )
    async with Client(params) as client:
        result = await client.call_tool("search_tickets", {"query": "VPN"})
    assert not result.is_error
    assert result.structured_content is not None
    titles = [unwrap(t["title"]) for t in result.structured_content["tickets"]]
    assert "VPN keeps disconnecting" in titles
