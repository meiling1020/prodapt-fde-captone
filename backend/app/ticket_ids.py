"""Ticket ID format and compatibility with versioned source data."""

TICKET_ID_PATTERN = r"^TKT-[A-Za-z0-9_-]{1,48}$"


def canonical_ticket_id(value: str) -> str:
    """Keep the suffix when upgrading an old ticket reference."""
    return "TKT-" + value[2:] if value.startswith("C-") else value


def legacy_ticket_id(value: str) -> str:
    """Keep old source fingerprints and approval digests reproducible."""
    return "C-" + value[4:] if value.startswith("TKT-") else value
