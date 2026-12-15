"""Ticket ID format and compatibility with versioned source data."""

from typing import Annotated

from pydantic import Field, TypeAdapter


TICKET_ID_PATTERN = r"^TKT-[A-Za-z0-9_-]{1,48}$"
NUMBERED_TICKET_ID_PATTERN = r"^TKT-[0-9]{3,4}$"
NUMBERED_TICKET_ID = TypeAdapter(Annotated[str, Field(pattern=NUMBERED_TICKET_ID_PATTERN)])


def source_ticket_replay_key(source: str, reference: str) -> str:
    return f"dataset-import/{source}/{reference}"


def canonical_ticket_id(value: str) -> str:
    """Keep the suffix when upgrading an old ticket reference."""
    return "TKT-" + value[2:] if value.startswith("C-") else value


def legacy_ticket_id(value: str) -> str:
    """Keep old source fingerprints and approval digests reproducible."""
    return "C-" + value[4:] if value.startswith("TKT-") else value
