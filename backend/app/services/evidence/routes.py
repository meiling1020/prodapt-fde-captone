"""Measure published traces inside the restricted processor. Return aggregates only."""

from dataclasses import asdict, dataclass
from datetime import datetime
from decimal import Decimal
from math import ceil

from pyproj import Geod

from ...contracts import GPSPattern

EARTH = Geod(ellps="WGS84")
MAX_SPEED_MPS = 100


@dataclass(frozen=True)
class Route:
    expected_km: Decimal
    actual_km: Decimal
    gps_coverage_pct: int
    max_gap_seconds: float
    sample_interval_seconds: int
    gps_jump: bool
    planned_seconds: int
    actual_seconds: int
    samples: int
    expected: int
    change: str | None
    implausible_legs: int = 0
    jump_pattern: GPSPattern | None = None

    @property
    def deviation(self):
        extra = self.actual_km - self.expected_km
        return extra > 1 and extra * 100 > self.expected_km * 20

    @property
    def gps_unreliable(self):
        return (self.gps_jump or not 80 <= self.gps_coverage_pct <= 100
                or not 0 < self.max_gap_seconds <= 60 or self.sample_interval_seconds <= 0
                or self.expected_km <= 0 or self.actual_km <= 0)

    @property
    def issue(self):
        if self.gps_unreliable:
            return "The GPS trace has a gap, insufficient coverage or implausible travel."
        delay = self.actual_seconds - self.planned_seconds
        if delay > 300 and delay * 100 > self.planned_seconds * 30:
            return "The trip exceeded both delay thresholds. Review traffic and stops."

    def summary(self):
        data = asdict(self)
        data.pop("implausible_legs")  # Detailed signals are scoped to Fraud.
        data.pop("jump_pattern")
        data["interval_seconds"] = data.pop("sample_interval_seconds")
        data["coverage_pct"] = data.pop("gps_coverage_pct")
        return dict(data, expected_km=str(self.expected_km), actual_km=str(self.actual_km))

    @classmethod
    def from_summary(cls, data):
        # MCP JSON carries decimals as strings to preserve precision.
        fields = data.copy()
        fields["sample_interval_seconds"] = fields.pop("interval_seconds")
        fields["gps_coverage_pct"] = fields.pop("coverage_pct")
        for key in ("expected_km", "actual_km"):
            fields[key] = Decimal(fields[key])
        return cls(**fields)


def jump_pattern(points, jump_ends) -> GPSPattern | None:
    """Classify only fully observed spans. An outlier is not evidence of intent."""
    if len(jump_ends) < 2:
        return None
    first, last = jump_ends[0], jump_ends[-1]
    before, after = points[first - 1], points[last]
    if after["sequence"] - before["sequence"] != last - first + 1:
        return None
    # At least one plausible leg separates distinct runs of implausible movement.
    if last - first + 1 > len(jump_ends):
        return "separate_jumps"
    if len(jump_ends) == 2:
        # Bypass the suspect sample only for this check, never for fare calculation.
        elapsed = (datetime.fromisoformat(after["occurred_at"])
                   - datetime.fromisoformat(before["occurred_at"])).total_seconds()
        distance = EARTH.inv(before["lon"], before["lat"], after["lon"], after["lat"])[2]
        if distance <= elapsed * MAX_SPEED_MPS:
            return "isolated_spike"
    return None


def reconstruct(trip, plan, points):
    """Ingestion validates coordinates. Check the schedule again after late arrivals."""
    start = datetime.fromisoformat(trip["pickup_time"])
    end = datetime.fromisoformat(trip["dropoff_time"])
    duration = (end - start).total_seconds()
    step = plan["interval_seconds"]
    expected = plan["expected"]
    if (plan["trip_id"] != trip["trip_id"] or duration <= 0 or len(points) < 2
            or expected != 1 + ceil(duration / step) or not plan.get("planned_seconds")):
        raise ValueError("Missing or inconsistent trace schedule")

    # Sequence follows event time, even if the input file arrived out of order.
    ordered = sorted(points, key=lambda p: datetime.fromisoformat(p["occurred_at"]))
    previous = None
    metres = longest = 0
    jump_ends = []
    for position, point in enumerate(ordered):
        offset = (datetime.fromisoformat(point["occurred_at"]) - start).total_seconds()
        index = point["sequence"]
        if (point["trip_id"] != trip["trip_id"] or not 0 <= index < expected
                or offset != min(duration, index * step)):
            raise ValueError("Point does not match schedule")
        if previous:
            gap = offset - last_offset
            if gap <= 0:
                raise ValueError("Duplicate sample")
            # WGS84 measures the leg in metres. Speeds over 100 m/s need review.
            leg = EARTH.inv(previous["lon"], previous["lat"], point["lon"], point["lat"])[2]
            if leg > gap * MAX_SPEED_MPS:
                jump_ends.append(position)
            metres += leg
            longest = max(longest, gap)
        previous, last_offset = point, offset
    if ordered[0]["sequence"] != 0 or last_offset != duration:
        raise ValueError("Missing endpoints")

    baseline = plan.get("planned_metres")
    change = plan.get("verified_change")
    if change:
        if (change["source"] not in ("rider", "dispatch")
                or not start <= datetime.fromisoformat(change["occurred_at"]) <= end):
            raise ValueError("Unverified route change")
        baseline = change["distance_metres"]
    if not baseline:
        raise ValueError("Missing planned distance")
    # Round only the total. Flooring coverage keeps 79.9% below the 80% gate.
    return Route(Decimal(baseline)/1000, Decimal(round(metres))/1000, len(points)*100//expected,
                 longest, step, bool(jump_ends), plan["planned_seconds"], int(duration), len(points),
                 expected, change["source"] if change else None, len(jump_ends),
                 jump_pattern(ordered, jump_ends))
