"""Reconcile a metered trip against its policy and published payment ledger."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from hashlib import sha256

from .routes import EARTH, Route, reconstruct

# Both frozen NYC PDFs have the same reviewed clauses after their title line.
CLAUSES_SHA256 = "dcfad38ceba5c46fee4d6d1ae157c9c1b8c3411d12f3e0ffdcf9e38eb8feb4ef"
FARE_POLICY = "DEMO-FARE-v1 §2"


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


def tariff(trip, fare, policy):
    """Only the two reviewed NYC tariff versions implement this formula."""
    pickup = datetime.fromisoformat(trip["pickup_time"])
    policy_id = policy["policy_id"]
    clauses = "\n".join(policy["clauses"][1:])
    start = datetime.fromisoformat(policy["effective_from"])
    end = datetime.fromisoformat(policy["effective_to"])
    if (policy_id not in ("NYC-fare-v1", "NYC-fare-v2") or fare["policy_id"] != policy_id
            or policy_id != f"NYC-fare-v{policy['version']}" or policy["category"] != "fare"
            or not policy["city"] == fare["city"] == "NYC"
            or not trip["currency"] == fare["currency"] == "USD"
            or not start <= pickup < end or sha256(clauses.encode()).hexdigest() != CLAUSES_SHA256):
        raise ValueError("Inapplicable policy")
    # Never copy arbitrary PDF text into the tool response.
    return {**{k: fare[k] for k in ("fixed_cents", "cents_per_100m", "billed_units")},
            "currency": "USD", "estimated_fare": trip["estimated_fare"],
            "policy": policy_id + " §§1–5"}


def balance(events, currency):
    """Return one reconciled charge. Multiple settlements need payment review first."""
    paid = None
    credit = Decimal(0)
    for event in events:
        if event["status"] in ("pending", "failed"):
            continue
        if event["currency"] != currency:
            return {}
        if event["status"] == "settled" and paid is None:
            paid = event
        # A repeated settlement notice is harmless only if the figures agree.
        if not paid or any(event[k] != paid[k] for k in ("payment_id", "obligation")):
            return {}
        if event["status"] == "correction":
            credit += Decimal(event["amount"])
        elif (event["amount"] != paid["amount"]
              or event.get("refundable_cents") != paid.get("refundable_cents")):
            return {}
    if not paid or paid.get("refundable_cents") is None:
        return {}
    return {"settled": paid["amount"], "previous_corrections": str(credit),
            "remaining": str(Decimal(paid["refundable_cents"])/100), "currency": currency}


def calculate(trip_id, trip, route: Route, fare, payment):
    """Rebuild both the billed and policy-eligible totals from protected tool results."""
    if not trip["currency"] == fare["currency"] == payment["currency"]:
        raise ValueError("Currency mismatch")
    demo = fare["policy"] == FARE_POLICY
    unit = 300 if demo else 100
    fixed = fare["fixed_cents"]
    rate = fare["rate_per_300m"] if demo else fare["cents_per_100m"]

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
                        fare["policy"], trip["currency"], components)


def demo_records():
    """Separate INR regression. Generate the GPS observations from a synthetic drive."""
    start = datetime.fromisoformat("2026-01-01T10:00:00+05:30")
    trip = dict(trip_id="T-101", pickup_time=start.isoformat(), currency="INR",
                dropoff_time=(start + timedelta(seconds=400)).isoformat(), final_fare="640.00")
    plan = dict(trip_id="T-101", interval_seconds=4, expected=101,
                planned_metres=10000, planned_seconds=400)
    points = []
    for i in range(101):
        if i in (20, 21, 70, 71):
            continue
        lon, lat, _ = EARTH.fwd(0, 0, 90, i*130)
        points.append(dict(trip_id="T-101", sequence=i, lon=lon, lat=lat,
                           occurred_at=(start + timedelta(seconds=i*4)).isoformat()))
    fare = dict(currency="INR", estimated_fare="380.00", fixed_cents=3800,
                rate_per_300m=1400, billed_units=43, policy=FARE_POLICY)
    charge = dict(payment_id="demo", obligation="ride", status="settled", currency="INR",
                  amount="640.00", refundable_cents=60000)
    ledger = balance([charge, dict(charge, status="correction", amount="40.00")], "INR")
    return {"trip_summary": dict(currency="INR", fixture=True, final_fare=trip["final_fare"]),
            "route_summary": reconstruct(trip, plan, points).summary(),
            "fare_breakdown": fare, "payment_status": ledger}
