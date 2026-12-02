"""Marks user-written text as data before it goes back to the model."""

import re

import structlog

from helpdesk_mcp.inputs import ZERO_WIDTH
from helpdesk_mcp.security.injection import detect

log = structlog.get_logger()

# Anything that could open or close our wrapper, however it is spaced or cased.
WRAPPER_TAG = re.compile(r"<(\s*/?\s*untrusted_content)", re.IGNORECASE)


def wrap(text: str, source: str) -> str:
    # Zero-width characters are dropped so they can't hide a wrapper tag from the
    # check below. The detector has already flagged them.
    text = WRAPPER_TAG.sub(r"&lt;\1", ZERO_WIDTH.sub("", text))
    return f'<untrusted_content source="{source}">\n{text}\n</untrusted_content>'


def guard(text: str, source: str, flags: list[str]) -> str:
    """Wrap `text`, appending any injection flags to `flags` as "source:flag"."""
    found = detect(text)
    if found:
        log.warning("injection_suspected", source=source, flags=found)
        flags.extend(f"{source}:{flag}" for flag in found)
    return wrap(text, source)
