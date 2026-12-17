"""Small, independent boundary cases for the route and fare rules."""

from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from app.agents.support import analyse_dispute
from app.services.evidence.fares import balance, calculate
from app.services.evidence.routes import Route, reconstruct

# Independent inputs for the arithmetic tests. Integration tests read real SQLite rows.
TRIP = dict(currency="INR", final_fare="640.00")
ROUTE = Route(Decimal("10"), Decimal("13"), 96, 12, 4, False, 400, 400, 97, 101, None)
FARE = dict(currency="INR", estimated_fare="380.00", fixed_cents=3800, unit_metres=300,
            rate_cents=1400, billed_units=43, policy="DEMO-FARE-v1 §2")
PAYMENT = dict(currency="INR", settled="640.00", previous_corrections="40.00", remaining="600")
DEMO = calculate("T-101", TRIP, ROUTE, FARE, PAYMENT)


@pytest.mark.parametrize("planned,actual,deviation", [
    ("10", "12", False), ("4", "5", False), ("4", "5.001", True), ("10", "12.001", True),
])
def test_both_distance_thresholds_are_strict(planned, actual, deviation):
    route = replace(DEMO.route, expected_km=Decimal(planned), actual_km=Decimal(actual))
    assert route.deviation is deviation


@pytest.mark.parametrize("planned,delay,review", [
    (800, 300, False), (1100, 330, False), (1100, 331, True), (800, 301, True),
])
def test_both_delay_thresholds_are_strict(planned, delay, review):
    route = replace(DEMO.route, planned_seconds=planned, actual_seconds=planned+delay)
    assert bool(route.issue) is review


def trace(step=20):
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    trip = dict(trip_id="T", pickup_time=start.isoformat(),
                dropoff_time=(start + timedelta(seconds=9*step)).isoformat())
    plan = dict(trip_id="T", interval_seconds=step, expected=10, planned_metres=1000, planned_seconds=180)
    # Missing samples 4 and 5 leave exactly 80% coverage and a three-step gap.
    points = [dict(trip_id="T", sequence=i, lon=i*.001, lat=0,
                   occurred_at=(start + timedelta(seconds=i*step)).isoformat())
              for i in reversed(range(10)) if i not in (4, 5)]
    return trip, plan, points


def test_reorder_and_coverage():
    trip, plan, points = trace()
    route = reconstruct(trip, plan, points)
    assert (route.gps_coverage_pct, route.max_gap_seconds) == (80, 60)
    assert not route.issue and route.actual_km == Decimal("1.002")
    assert reconstruct(*trace(21)).issue
    assert reconstruct(trip, plan, points[:1]+points[2:]).issue
    for bad in (points[1:], points[:-1], points+[points[1]], [dict(points[0], trip_id="X")]+points[1:]):
        with pytest.raises(ValueError):
            reconstruct(trip, plan, bad)


def test_meter_mismatch_and_demo_components():
    assert DEMO.components == dict(fixed_cents=3800, rate_cents=1400, unit_metres=300,
                                   billed_units=43, eligible_units=33)
    for fare in (dict(FARE, billed_units=42), dict(FARE, fixed_cents=3700), dict(FARE, currency="USD")):
        with pytest.raises(ValueError):
            calculate("T-101", TRIP, ROUTE, fare, PAYMENT)


def test_payment_overlap_and_repeated_notifications():
    paid = dict(payment_id="A", obligation="ride", status="settled", amount="640.00",
                currency="INR", refundable_cents=60000)
    correction = dict(paid, status="correction", amount="40.00")
    ledger = [dict(paid, status="pending"), paid, dict(paid, event_id="repeat"), correction]
    assert balance(ledger, "INR") == PAYMENT
    assert balance(ledger[:1], "INR") == {"review_reason": "settlement_missing"}
    assert balance(ledger + [dict(paid, payment_id="B")], "INR") == {"review_reason": "multiple_settlements"}
    for other in (dict(paid, amount="639.00"),
                  dict(correction, obligation="other"), dict(correction, currency="USD")):
        assert balance(ledger+[other], "INR") == {"review_reason": "conflicting_payment"}


def disposition(evidence):
    return analyse_dispute("TKT-101", evidence, trip_id="T-101", policy=FARE["policy"])


@pytest.mark.parametrize("changes", [
    {"trip_id": "T-other"}, {"route": None}, {"settled": None}, {"correct_fare": None},
    {"prior_corrections": None}, {"remaining_refundable": None},
    {"policy": None}, {"policy": "obsolete"},
    {"route": replace(DEMO.route, gps_jump=True)},
    {"route": replace(DEMO.route, gps_coverage_pct=79)},
    {"route": replace(DEMO.route, max_gap_seconds=61)},
    {"route": replace(DEMO.route, actual_km=Decimal("12"))},
    {"remaining_refundable": Decimal("601.00")},
])
def test_missing_or_unreliable_evidence_requires_review(changes):
    result = disposition(replace(DEMO, **changes))
    assert result["recommendation"] == "needs_review"
    assert result["explanation"] and "amount" not in result


def test_quote_does_not_set_compensation_and_balance_caps_it():
    evidence = replace(DEMO, estimated=Decimal("1.00"))
    assert disposition(evidence)["amount"] == "100.00"
    capped = replace(evidence, remaining_refundable=Decimal("30.15"))
    assert disposition(capped)["amount"] == "30.15"
    corrected = replace(evidence, prior_corrections=Decimal("140.00"),
                        remaining_refundable=Decimal("500.00"))
    result = disposition(corrected)
    assert result["recommendation"] == "no_refund" and result["amount"] == "0.00"
    assert result["evidence"] == ["T-101", "DEMO-FARE-v1 §2"]


def test_verified_detour_is_not_a_jump():
    trip, plan, points = trace()
    # An extra 3.3 km over a minute is plausible, even with a large detour.
    for point in points:
        if point["sequence"] >= 6:
            point["lon"] += .03
    assert reconstruct(trip, plan, points).deviation
    plan["verified_change"] = dict(source="dispatch", occurred_at=points[2]["occurred_at"],
                                   distance_metres=4340)
    route = reconstruct(trip, plan, points)
    assert not route.issue and not route.deviation
    assert route.implausible_legs == 0 and route.jump_pattern is None


@pytest.mark.parametrize("positions", [(3,), (2, 7)])
def test_missing_sample_inside_jump_span_suppresses_pattern(positions):
    trip, plan, points = trace()
    for point in points:
        if point["sequence"] in positions:
            point["lat"] = .1
    route = reconstruct(trip, plan, points)
    assert route.gps_unreliable and route.implausible_legs >= 2
    assert route.jump_pattern is None


def test_two_fast_legs_without_a_plausible_bypass_are_not_an_isolated_spike():
    trip, plan, points = trace()
    for point in points:
        point["lat"] = min(point["sequence"], 2) * .04
    route = reconstruct(trip, plan, points)
    assert route.implausible_legs == 2 and route.gps_unreliable
    assert route.jump_pattern is None
