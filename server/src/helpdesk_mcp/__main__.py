import logging
import sys

import structlog

from helpdesk_mcp.app import create_server, transport_security
from helpdesk_mcp.config import Settings


def _configure_logging() -> None:
    # stdout carries the MCP protocol on stdio, so logs must go to stderr.
    logging.basicConfig(stream=sys.stderr, level=logging.INFO, format="%(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    structlog.configure(
        processors=[
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.processors.JSONRenderer(),
        ],
        logger_factory=structlog.PrintLoggerFactory(file=sys.stderr),
    )


def main() -> None:
    _configure_logging()
    settings = Settings()
    if settings.dev_identity:
        structlog.get_logger().warning(
            "DEV_IDENTITY ACTIVE: every request runs as a fixed user without authentication. "
            "Never use this outside local development.",
            dev_identity=settings.dev_identity,
        )
    server = create_server(settings)
    if settings.transport == "stdio":
        server.run("stdio")
    else:
        server.run(
            "streamable-http",
            host=settings.host,
            port=settings.port,
            stateless_http=True,
            transport_security=transport_security(settings),
        )


if __name__ == "__main__":
    main()
