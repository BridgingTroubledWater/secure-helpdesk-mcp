"""Prepares backend data for the caller: redact PII for their role, then wrap user text."""

from helpdesk_mcp.models import KBArticle, Ticket, TicketSummary
from helpdesk_mcp.security.redaction import redact_text
from helpdesk_mcp.security.untrusted import guard


def ticket_summary[T: TicketSummary](ticket: T, role: str) -> T:
    flags: list[str] = []
    title = guard(redact_text(ticket.title, role), f"ticket:{ticket.id}:title", flags)
    return ticket.model_copy(update={"title": title, "security_flags": flags})


def ticket(ticket: Ticket, role: str) -> Ticket:
    ticket = ticket_summary(ticket, role)
    flags = ticket.security_flags

    def clean(text: str, source: str) -> str:
        return guard(redact_text(text, role), f"ticket:{ticket.id}:{source}", flags)

    comments = [
        c.model_copy(update={"body": clean(c.body, f"comment:{c.id}")}) for c in ticket.comments
    ]
    return ticket.model_copy(
        update={"description": clean(ticket.description, "description"), "comments": comments}
    )


def kb_article(article: KBArticle) -> KBArticle:
    flags: list[str] = []
    source = f"kb:{article.id}"
    title = guard(article.title, f"{source}:title", flags)
    body = guard(article.body, f"{source}:body", flags)
    return article.model_copy(update={"title": title, "body": body, "security_flags": flags})
