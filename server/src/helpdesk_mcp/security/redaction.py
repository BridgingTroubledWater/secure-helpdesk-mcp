"""Role-aware PII redaction for tool output.

Free text is matched with regexes, which catch the usual ways of writing an email
address or phone number but not every one (e.g. "lisa at example dot com").
"""

import re

from helpdesk_mcp.models import User

EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
# Runs of digits, spaces, dashes and brackets; only counted as a phone number with 9+ digits,
# so dates and ticket numbers survive.
PHONE = re.compile(r"\+?\(?\d[\d ()-]{6,}\d")
MIN_PHONE_DIGITS = 9

VISIBLE_CONTACTS = {
    "employee": frozenset(),
    "agent": frozenset({"email"}),
    "admin": frozenset({"email", "phone"}),
}


def _phone(match: re.Match[str]) -> str:
    digits = sum(ch.isdigit() for ch in match.group())
    return "[phone redacted]" if digits >= MIN_PHONE_DIGITS else match.group()


def redact_text(text: str, role: str) -> str:
    visible = VISIBLE_CONTACTS[role]
    if "email" not in visible:
        text = EMAIL.sub("[email redacted]", text)
    if "phone" not in visible:
        text = PHONE.sub(_phone, text)
    return text


def redact_user(user: User, role: str) -> User:
    visible = VISIBLE_CONTACTS[role]
    return user.model_copy(
        update={
            "email": user.email if "email" in visible else None,
            "phone": user.phone if "phone" in visible else None,
            "manager_id": user.manager_id if role != "employee" else None,
        }
    )
