"""Build v4 locally from verified v3 files without regenerating the NYC sample."""

import json
import math
import random
import shutil
import tempfile
from collections import Counter
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

from pyproj import Geod
from reportlab.pdfgen.canvas import Canvas

from scripts.generate_data import DATA_DIR, DatasetError, digest, write_rows, zones

ROOT = DATA_DIR / "generated"
PARENT = "0c8354604aa20c436742160ac63fa5ab24c93109e43ef9b01879d9a948b0775e"
EARTH = Geod(ellps="WGS84")
# These names stay in the generator and offline answer files only.
SCENARIOS = ("jump", "gap", "clean", "detour", "traffic", "requested",
             "alternative", "corrected", "pending", "capped")
EXTRA_DISTANCE = {"detour", "requested", "alternative", "corrected", "capped"}


def rows(folder, name):
    with (folder / (name + ".jsonl")).open() as stream:
        yield from map(json.loads, stream)


def hashes(folder):
    return {str(p.relative_to(folder)): digest(p) for p in folder.rglob("*")
            if p.is_file() and p != folder / "manifest.json"}


def policy_for(policies, pickup):
    instant = datetime.fromisoformat(pickup)
    eligible = [p for p in policies if p["city"] == "NYC" and p["category"] == "fare"
                and datetime.fromisoformat(p["effective_from"]) <= instant
                < datetime.fromisoformat(p["effective_to"])]
    if len(eligible) != 1:
        raise DatasetError("missing or ambiguous fare policy")
    return eligible[0]["policy_id"]


def fare_pdf(folder, policy):
    # Retain clause 1 for the existing policy question set.
    pdf = Canvas(str(folder / policy["file"]), invariant=1)
    pdf.setFont("Helvetica", 10)
    lines = [
        f"Synthetic policy {policy['policy_id']} / {policy['effective_from']} to {policy['effective_to']} (exclusive)",
        "1. Deduct earlier corrections from a verified overcharge.",
        "2. Require settlement, at least 80% GPS coverage, no gaps over 60 s and no implausible jumps.",
        "3. Review delays above both 30% and 300 s. Refer uncertain evidence for review.",
        "4. For excess above both 20% and 1 km, use planned distance unless a rider change or",
        "   dispatch alternative is verified. Otherwise use measured travel. Round to nearest 100 m.",
        "5. Apply the quoted fixed fee plus the rate per 100 m. Cap proposals at refundable funds.",
        "6. Independent human approval is required before any simulated refund.",
    ]
    for i, line in enumerate(lines):
        pdf.drawString(40, 780 - i*20, line)
    pdf.save()


def route(trip, anchors, scenario, step):
    start = datetime.fromisoformat(trip["pickup_time"])
    seconds = int((datetime.fromisoformat(trip["dropoff_time"]) - start).total_seconds())
    offsets = [*range(0, seconds, step), seconds]
    # Geod uses longitude first. The synthetic point store uses named coordinates.
    a, b = [anchors[trip[key]][::-1] for key in ("pickup_zone", "dropoff_zone")]
    angle, _, direct = EARTH.inv(*a, *b)
    baseline = direct or 1000  # A same-zone control goes 500 m out and back.
    distance = baseline
    if scenario in EXTRA_DISTANCE:
        distance += max(1500, baseline * .4)
    middle = EARTH.fwd(*a, angle, direct/2)[:2]
    height = math.sqrt(max(0, distance**2 - direct**2))/2
    bend = EARTH.fwd(*middle, angle+90, height)[:2]
    pause = max(320, seconds//3) if scenario == "traffic" else 0
    if seconds <= pause or len(offsets) < 8:
        raise DatasetError("trip too short for route simulation")
    pivot = len(offsets)//2
    points = []
    for i, offset in enumerate(offsets):
        # Keep the planned sample count even when observations are missing.
        if scenario == "gap" and pivot <= i < pivot + math.ceil(60/step):
            continue
        if i <= pivot:
            origin, end = a, bend
            fraction = offset/offsets[pivot]
        else:
            origin, end = bend, b
            fraction = max(0, (offset-offsets[pivot]-pause)/(seconds-offsets[pivot]-pause))
        bearing, _, length = EARTH.inv(*origin, *end)
        lon, lat, _ = EARTH.fwd(*origin, bearing, length*fraction)
        if scenario == "jump" and i == pivot:
            lat += .25
        points.append(dict(trip_id=trip["trip_id"], sequence=i, lat=round(lat, 7),
                           lon=round(lon, 7), occurred_at=(start+timedelta(seconds=offset)).isoformat()))
    points[1], points[2] = points[2], points[1]  # Replay must use event time.
    plan = dict(trip_id=trip["trip_id"], interval_seconds=step, expected=len(offsets),
                planned_metres=round(baseline), planned_seconds=seconds-pause)
    if scenario in ("requested", "alternative"):
        plan["verified_change"] = dict(source="rider" if scenario == "requested" else "dispatch",
                                       occurred_at=trip["pickup_time"], distance_metres=round(distance))
    return plan, points, round(distance)


def money(cents):
    return f"{Decimal(cents)/100:.2f}"


def bill(trip, scenario, planned, travelled, policy):
    # Split the existing TLC fare proxy into synthetic metered and fixed charges.
    ref = trip["trip_id"]
    total = int(Decimal(trip["final_fare"])*100)
    units = (travelled+50)//100
    rate = min(10, total//(2*units))
    if rate < 1:
        raise DatasetError("insufficient fare for synthetic tariff")
    fare = dict(trip_id=ref, currency="USD", city="NYC", policy_id=policy,
                fixed_cents=total-units*rate, cents_per_100m=rate, billed_units=units)
    excess = (units-(planned+50)//100)*rate
    credit = excess//2 if scenario == "corrected" else 0
    available = excess//2 if scenario == "capped" else total-credit
    end = datetime.fromisoformat(trip["dropoff_time"])
    events = [dict(event_id="EV-"+ref, payment_id="P-"+ref, obligation="O-"+ref, trip_id=ref,
                   currency="USD", occurred_at=end.isoformat(), amount=money(total),
                   status="pending" if scenario == "pending" else "settled",
                   refundable_cents=0 if scenario == "pending" else available)]
    if credit:
        events.append(dict(events[0], event_id="CR-"+ref, status="correction", amount=money(credit),
                           occurred_at=(end+timedelta(minutes=1)).isoformat()))
    # Generate the offline oracle from the simulated event, never from a v3 label.
    decision, amount = "no_refund", None
    if scenario in ("jump", "gap", "traffic", "pending"):
        decision = "needs_review"
    elif scenario in ("detour", "corrected", "capped"):
        decision, amount = "refund", money(min(excess-credit, available))
    return fare, events, dict(scenario=scenario, gt_decision=decision, amount=amount)


def enrich_split(folder, policies, anchors, seed):
    held = folder.name == "holdout"
    plans = [] if held else list(rows(folder, "traces"))
    # Reuse the 50 test IDs and expand the development controls from four to ten.
    ids = [r["trip_id"] for r in (rows(folder, "disputes") if held else plans[:10])]
    scenarios = list(SCENARIOS) * (5 if held else 1)
    trips = {t["trip_id"]: t for t in rows(folder, "trips") if t["trip_id"] in ids}
    if held:
        rng = random.Random(seed)
        rng.shuffle(scenarios)
        # Leave room for a stationary period on the delay examples.
        for i, ref in enumerate(ids):
            if scenarios[i] == "traffic" and trips[ref]["trip_time"] < 800:
                j = next(j for j, k in enumerate(ids)
                         if trips[k]["trip_time"] >= 800 and scenarios[j] != "traffic")
                scenarios[i], scenarios[j] = scenarios[j], scenarios[i]
    cases, fares, answers, gps = [], [], [], []
    payments = [] if held else list(rows(folder, "payments"))
    points = [] if held else [r for r in rows(folder, "points") if r["trip_id"] not in trips]
    plans = plans[len(ids):]
    for i, (ref, scenario) in enumerate(zip(ids, scenarios, strict=True)):
        trip = trips[ref]
        policy = policy_for(policies, trip["pickup_time"])
        step = 4 if (not held and i < 4) or (held and i == scenarios.index("jump")) else 20
        plan, samples, metres = route(trip, anchors, scenario, step)
        fare, events, answer = bill(trip, scenario, plan["planned_metres"], metres, policy)
        case_id = "C-F-"+ref
        cases.append(dict(case_id=case_id, trip_id=ref, type="fare_dispute", assigned_to="OP-01",
                          access_label="support", evidence_version=trip["evidence_version"],
                          description="Please review my route and fare."))
        answers.append(dict(answer, case_id=case_id))
        gps.append(dict(trip_id=ref, anomaly=scenario if scenario in ("jump", "gap") else "clean"))
        plans.append(plan)
        points.extend(samples)
        fares.append(fare)
        payments.extend(events)
    for name, records in dict(disputes=cases, fares=fares, payments=payments,
                              points=points, traces=plans).items():
        write_rows(folder / (name+".jsonl"), records)
    return answers, gps


def enrich(output=ROOT / "v4"):
    source = ROOT / "v3"
    # Temporary replay destinations are allowed outside the frozen tree.
    nested = output.resolve().parent != ROOT.resolve() and output.resolve().is_relative_to(ROOT.resolve())
    if output.exists() or output.is_symlink() or nested:
        raise DatasetError("destination exists or is inside a frozen dataset")
    manifest = source / "manifest.json"
    if digest(manifest) != PARENT:
        raise DatasetError("unexpected parent manifest")
    meta = json.loads(manifest.read_text())
    if hashes(source) != meta["hashes"]:
        raise DatasetError("parent files changed")
    raw = DATA_DIR / "raw"
    paths = {}
    for name, expected in meta["sources"].items():
        path = raw / name
        if path.suffix in (".shp", ".shx", ".dbf", ".prj", ".csv") and name.startswith("nyc_tlc/"):
            if digest(path) != expected:
                raise DatasetError("zone reference changed")
            paths["zones" if path.suffix == ".csv" else path.suffix[1:]] = path
    _, anchors = zones(paths)
    # Build in a private sibling and publish only after all checks succeed.
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        work = shutil.copytree(source, Path(temp) / "v4")
        dev, held, labels = (work / name for name in ("development", "holdout", "evaluation"))
        policies = list(rows(dev, "policies"))
        for policy in policies:
            if policy["category"] == "fare" and policy["city"] == "NYC":
                fare_pdf(dev, policy)
        controls, gps = enrich_split(dev, policies, anchors, meta["seed"])
        answers, held_gps = enrich_split(held, policies, anchors, meta["seed"])
        write_rows(labels / "development_disputes.jsonl", controls)
        write_rows(labels / "disputes.jsonl", answers)
        write_rows(labels / "gps.jsonl", gps + held_gps)
        counts = Counter()
        for folder in (dev, held):
            for path in folder.glob("*.jsonl"):
                counts[path.stem] += sum(1 for _ in rows(folder, path.stem))
        if abs(counts.total()-110000) > 5500:
            raise DatasetError("extended record budget exceeded")
        intervals = Counter(str(r["interval_seconds"]) for f in (dev, held) for r in rows(f, "traces"))
        meta.update(dataset_version="v4", schema="v4", parent_sha256=PARENT, counts=counts,
                    total=counts.total(), variance=counts.total()-110000, intervals=intervals,
                    hashes=hashes(work))
        meta["synthetic"].extend(["planned routes and verified changes", "NYC fare components and payment limits"])
        (work / "manifest.json").write_text(json.dumps(meta, sort_keys=True, indent=2)+"\n")
        work.chmod(0o700)
        work.rename(output)
    return meta


if __name__ == "__main__":
    data = enrich()
    print(data["total"], data["intervals"], digest(ROOT / "v4/manifest.json"))
