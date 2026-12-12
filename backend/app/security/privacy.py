"""Keep the mapping between rider references and random aliases inside intake."""

from uuid import uuid4

from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from ..models import RiderAlias


def rider_alias(db: Session, reference: str) -> str:
    """Reuse the same opaque alias when a rider submits another report."""
    # The first insert wins even if two reports arrive for this rider at once.
    db.execute(
        insert(RiderAlias)
        .values(reference=reference, alias=f"RIDER-{uuid4().hex}")
        .on_conflict_do_nothing(index_elements=["reference"])
    )
    return db.get(RiderAlias, reference).alias
