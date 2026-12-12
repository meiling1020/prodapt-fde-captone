"""First Support workflow using one protected trip summary and a synthetic policy."""

from dataclasses import dataclass
from decimal import Decimal

from ..security.privacy import FARE_SUMMARY, protected_text


@dataclass(frozen=True)
class Route:
    expected_km: Decimal
    actual_km: Decimal
    gps_coverage_pct: int
    max_gap_seconds: int
    sample_interval_seconds: int
    gps_jump: bool


@dataclass(frozen=True)
class FareEvidence:
    """These figures come from the demo records, never the Rider's message."""
    trip_id: str
    route: Route | None
    estimated: Decimal
    settled: Decimal | None
    correct_fare: Decimal | None
    prior_corrections: Decimal | None
    remaining_refundable: Decimal | None
    policy: str | None


# The policy covers verified excess from an unapproved detour on this fixture.
# RHC-014 and RHC-015 will replace the verified inputs and fixed policy lookup.
FARE_POLICY = "DEMO-FARE-v1 §2"
DEMO_FARE = FareEvidence(
    trip_id="T-101",
    route=Route(expected_km=Decimal("10"), actual_km=Decimal("13"), gps_coverage_pct=96,
                max_gap_seconds=12, sample_interval_seconds=4, gps_jump=False),
    estimated=Decimal("380.00"), settled=Decimal("640.00"), correct_fare=Decimal("500.00"),
    prior_corrections=Decimal("40.00"), remaining_refundable=Decimal("600.00"),
    policy=FARE_POLICY,
)


def needs_review(case_id: str, reason: str) -> dict:
    """Leave the amount absent when the available records cannot justify a decision."""
    return {
        "case_id": case_id, "mode": "fixture", "recommendation": "needs_review",
        "explanation": reason, "evidence": [], "next_step": "Review the missing or unreliable evidence",
    }


def analyse_dispute(case_id: str, evidence: FareEvidence | None) -> dict:
    """Recommend a disposition. This function cannot approve or issue a refund."""
    # This first fixture is valid only for its original case and trip.
    if (case_id != "C-101" or evidence is None or evidence.trip_id != "T-101"
            or evidence.route is None):
        return needs_review(case_id, "No verified trip and route are linked to this case.")
    if evidence.policy != FARE_POLICY:
        return needs_review(case_id, "The applicable fare policy could not be verified.")

    route = evidence.route
    # A longer route only counts when the GPS record is reliable.
    if (route.gps_jump is not False or not 80 <= route.gps_coverage_pct <= 100
            or not 0 <= route.max_gap_seconds <= 60 or route.sample_interval_seconds <= 0
            or route.expected_km <= 0 or route.actual_km <= 0):
        return needs_review(case_id, "The route evidence is unreliable.")
    excess = max(Decimal(0), route.actual_km - route.expected_km)
    percent = excess * 100 / route.expected_km
    deviation = excess > 1 and percent > 20

    settled = evidence.settled
    justified = evidence.correct_fare
    prior = evidence.prior_corrections
    remaining = evidence.remaining_refundable
    # Zero is a valid amount. An unknown correction or balance cannot default to zero.
    for value in (settled, justified, prior, remaining):
        if value is None or not value.is_finite() or value < 0 or value != value.quantize(Decimal("0.01")):
            return needs_review(case_id, "Payment or reconstructed fare evidence is missing or invalid.")
    if prior > settled or remaining > settled - prior:
        return needs_review(case_id, "The payment balance conflicts with previous corrections.")

    # The quote is only an estimate. Compare the settlement with the verified fare.
    overcharge = max(Decimal(0), settled - justified)
    if overcharge and not deviation:
        return needs_review(case_id, "The route does not establish a covered detour.")
    outstanding = max(Decimal(0), overcharge - prior)
    amount = min(remaining, outstanding)
    explanation = (
        f"The ₹{evidence.estimated:.2f} quote was an estimate. "
        f"₹{settled:.2f} settled against ₹{justified:.2f} justified gives ₹{overcharge:.2f} "
        f"in excess. Prior corrections of ₹{prior:.2f} leave ₹{outstanding:.2f} outstanding."
    )
    if amount < outstanding:
        explanation += f" Refundable funds limit the recommendation to ₹{amount:.2f}."

    return {
        "case_id": case_id, "mode": "fixture", "route_deviation": deviation,
        "excess_km": float(excess), "excess_pct": float(percent),
        "recommendation": "refund" if amount else "no_refund",
        "amount": f"{amount:.2f}", "currency": "INR", "explanation": explanation,
        "evidence": [evidence.trip_id, evidence.policy],
        "policy_summary": protected_text(FARE_SUMMARY, clause=True),
        "next_step": "Submit for independent refund approval" if amount else "No further refund due",
    }
