"""Reconcile a metered trip against its policy and published payment ledger."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from hashlib import sha256

from ...security.privacy import FARE_SUMMARY
from .routes import Route

# Both frozen NYC policies have the same reviewed clauses after their title line.
CLAUSES_SHA256 = "dcfad38ceba5c46fee4d6d1ae157c9c1b8c3411d12f3e0ffdcf9e38eb8feb4ef"
# Only reviewed policy versions can supply text or define a meter unit.
# The trip, charge, rate and observed distance always come from published records.
REVIEWED = {
    "NYC-fare-v1": ("NYC", 1, "USD", 100, CLAUSES_SHA256, "§§1–6"),
    "NYC-fare-v2": ("NYC", 2, "USD", 100, CLAUSES_SHA256, "§§1–6"),
    "DEMO-FARE-v1": ("Demo", 1, "INR", 300, sha256(FARE_SUMMARY.encode()).hexdigest(), "§2"),
}


@dataclass(frozen=True)
class FareEvidence:
    trip_id: str
    route: Route
    estimated: Decimal
    settled: Decimal
    correct_fare: Decimal
    prior_corrections: Decimal
    remaining_refundable: Decimal
    policy: str
    currency: str
    components: dict
    fixture: bool = False


def tariff(trip, fare, policy):
    """Verify the stored policy and meter before exposing a citation."""
    pickup = datetime.fromisoformat(trip["pickup_time"])
    policy_id = policy["policy_id"]
    clauses = "\n".join(policy["clauses"][1:])
    start = datetime.fromisoformat(policy["effective_from"])
    end = datetime.fromisoformat(policy["effective_to"])
    city, version, currency, unit, expected, sections = REVIEWED[policy_id]
    # Older SQLite imports retain the original v4 rate field.
    rate = fare.get("rate_cents", fare.get("cents_per_100m"))
    if (fare["policy_id"] != policy_id or policy["version"] != version or policy["category"] != "fare"
            or not policy["city"] == fare["city"] == city or not trip["currency"] == fare["currency"] == currency
            or not start <= pickup < end or sha256(clauses.encode()).hexdigest() != expected
            or fare.get("unit_metres", 100) != unit or not rate or rate < 0):
        raise ValueError("Inapplicable policy")
    return dict(fixed_cents=fare["fixed_cents"], rate_cents=rate, billed_units=fare["billed_units"],
                unit_metres=unit, currency=currency, estimated_fare=trip["estimated_fare"],
                policy=f"{policy_id} {sections}")


def balance(events, currency):
    """Project one settlement or a fixed reason for payment review."""
    paid = None
    credit = Decimal(0)
    for event in events:
        if event["status"] in ("pending", "failed"):
            continue
        if event["currency"] != currency:
            return {"review_reason": "conflicting_payment"}
        if event["status"] == "settled" and paid is None:
            paid = event
        if paid and event["status"] == "settled" and event["payment_id"] != paid["payment_id"]:
            return {"review_reason": "multiple_settlements"}
        # A repeated settlement notice is harmless only if the figures agree.
        if not paid or any(event[k] != paid[k] for k in ("payment_id", "obligation")):
            return {"review_reason": "conflicting_payment"}
        if event["status"] == "correction":
            credit += Decimal(event["amount"])
        elif (event["amount"] != paid["amount"]
              or event.get("refundable_cents") != paid.get("refundable_cents")):
            return {"review_reason": "conflicting_payment"}
    if not paid:
        return {"review_reason": "settlement_missing"}
    if paid.get("refundable_cents") is None:
        return {"review_reason": "refundable_balance_missing"}
    return {"settled": paid["amount"], "previous_corrections": str(credit),
            "remaining": str(Decimal(paid["refundable_cents"])/100), "currency": currency}


def calculate(trip_id, trip, route: Route, fare, payment):
    """Rebuild both the billed and policy-eligible totals from protected tool results."""
    if not trip["currency"] == fare["currency"] == payment["currency"]:
        raise ValueError("Currency mismatch")
    unit = fare["unit_metres"]
    fixed = fare["fixed_cents"]
    rate = fare["rate_cents"]

    def units(km):
        # Round to the nearest tariff unit, including exact half units.
        return (int(km * 1000) + unit//2)//unit

    billed = units(route.actual_km)
    paid = Decimal(payment["settled"])
    if (billed != fare["billed_units"] or fixed + rate*billed != paid*100
            or paid != Decimal(trip["final_fare"])):
        raise ValueError("Meter and settlement disagree")
    eligible = units(route.expected_km) if route.deviation else billed
    justified = Decimal(fixed + rate*eligible)/100
    components = dict(fixed_cents=fixed, unit_metres=unit, rate_cents=rate,
                      billed_units=billed, eligible_units=eligible)
    return FareEvidence(trip_id, route, Decimal(fare["estimated_fare"]), paid, justified,
                        Decimal(payment["previous_corrections"]), Decimal(payment["remaining"]),
                        fare["policy"], trip["currency"], components, trip.get("fixture", False))
