"""Heuristic prompt-injection detector. It flags suspicious text; it never changes it.

Patterns like these catch the lazy attacks, not a determined attacker. The real
defences are the scope checks and confirmation for destructive tools.
"""

import re

from helpdesk_mcp.inputs import ZERO_WIDTH
from helpdesk_mcp.security.scopes import TOOL_SCOPES

PATTERNS = {
    "ignore_instructions": re.compile(
        r"\b(ignore|disregard|forget)\b.{0,40}\b(instructions|rules|prompts?|guidelines)\b",
        re.IGNORECASE | re.DOTALL,
    ),
    "fake_role_marker": re.compile(
        r"<\s*/?\s*(system|assistant|untrusted_content)\b|^\s*(system|assistant)\s*:",
        re.IGNORECASE | re.MULTILINE,
    ),
    "tool_name": re.compile(r"\b(" + "|".join(TOOL_SCOPES) + r")\b"),
    "hidden_html_comment": re.compile(r"<!--.*?-->", re.DOTALL),
    "base64_blob": re.compile(r"[A-Za-z0-9+/]{40,}={0,2}"),
}


def detect(text: str) -> list[str]:
    """Names of the patterns found in `text`, zero-width characters included."""
    flags = ["zero_width_chars"] if ZERO_WIDTH.search(text) else []
    visible = ZERO_WIDTH.sub("", text)
    return flags + [name for name, pattern in PATTERNS.items() if pattern.search(visible)]
