"""Shared constrained input types for tool arguments."""

import re
import unicodedata
from typing import Annotated, Literal

from pydantic import AfterValidator, Field

ZERO_WIDTH = re.compile("[\u200b-\u200f\u2060-\u2064\ufeff]")


def _clean_text(value: str) -> str:
    value = ZERO_WIDTH.sub("", value)
    for ch in value:
        if ch not in "\n\t" and unicodedata.category(ch) == "Cc":
            raise ValueError("control characters are not allowed")
    if not value.strip():
        raise ValueError("must not be blank")
    return value


Title = Annotated[str, Field(min_length=3, max_length=200), AfterValidator(_clean_text)]
Body = Annotated[str, Field(min_length=1, max_length=5000), AfterValidator(_clean_text)]
Query = Annotated[str, Field(min_length=1, max_length=200), AfterValidator(_clean_text)]
Id = Annotated[int, Field(gt=0)]
Limit = Annotated[int, Field(ge=1, le=50)]

Status = Literal["open", "in_progress", "resolved", "closed"]
Priority = Literal["low", "medium", "high", "critical"]
Category = Literal["hardware", "software", "network", "access", "email", "other"]
