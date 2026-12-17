"""Day 32 golden set for the Support-to-Fraud LangGraph handoff."""
import argparse
import asyncio
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from langsmith import evaluate
from langsmith.schemas import Example

from app.agents import monitoring, support

DATASET = "ridedesk-handoff-v1"
SUPPORT = ["support.route_summary"]
FULL = SUPPORT + ["fraud.route_summary", "fraud.gps_consistency"]
# Scenario, expected outcome and exact permitted tool sequence.
GOLD = {
    "jump": ("unexplained_jump", FULL),
    "disagree": ("inconclusive", FULL),
    "missing": ("no_finding", FULL),
    "stale": ("no_finding", SUPPORT),
    "wrong_trip": ("no_finding", SUPPORT),
    "route_review": ("no_handoff", SUPPORT),
    "tool_error": ("no_handoff", SUPPORT),
}


def target(inputs):
    scenario = inputs["scenario"]
    calls = []

    @asynccontextmanager
    async def connect(*args, agent, **kwargs):
        binding = dict(ticket_id="fixture", trip_id="trip", evidence_version="v1")
        if agent == "fraud":
            if scenario == "stale":
                binding["evidence_version"] = "v2"
            if scenario == "wrong_trip":
                binding["trip_id"] = "other"

        async def call_tool(name, arguments):
            calls.append(f"{agent}.{name}")
            if name == "route_summary":
                data = {"gps_jump": scenario != "route_review", "status": "needs_review"}
            elif name == "gps_consistency":
                data = {} if scenario == "missing" else {"implausible_legs": int(scenario != "disagree")}
            else:
                raise AssertionError("Unexpected tool")
            return SimpleNamespace(isError=scenario == "tool_error", structuredContent=data)

        yield SimpleNamespace(call_tool=call_tool), binding

    # Isolated CLI process. Never send evaluation calls to the operational project.
    with patch.object(support, "connect", connect), patch.object(monitoring, "_record"):
        result = asyncio.run(support.collect_evidence(None, "", "fixture"))
    finding = result.get("finding")
    outcome = "no_finding" if "handoff" in result else "no_handoff"
    return {"outcome": finding.uncertainty if finding else outcome, "calls": calls}


def decision(outputs, reference_outputs):
    return outputs["outcome"] == reference_outputs["outcome"]


def tool_sequence(outputs, reference_outputs):
    return outputs["calls"] == reference_outputs["calls"]


def examples():
    dataset_id = uuid4()
    return [Example(id=uuid4(), dataset_id=dataset_id, inputs={"scenario": name},
                    outputs={"outcome": outcome, "calls": calls})
            for name, (outcome, calls) in GOLD.items()]


def publish(client, rows):
    if not client.has_dataset(dataset_name=DATASET):
        dataset = client.create_dataset(DATASET)
        client.create_examples(dataset_id=dataset.id, examples=[
            {"inputs": row.inputs, "outputs": row.outputs} for row in rows])
    saved = list(client.list_examples(dataset_name=DATASET))
    expected = {r.inputs["scenario"]: r.outputs for r in rows}
    actual = {s.inputs["scenario"]: s.outputs for s in saved}
    if len(saved) != len(rows) or actual != expected:
        raise ValueError("Remote golden set differs. Use a new dataset version.")
    return saved


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--publish", action="store_true", help="Upload synthetic LangSmith experiment")
    args = parser.parse_args()
    rows = examples()
    evaluators = [decision, tool_sequence]
    if args.publish:
        client = monitoring._client()
        results = evaluate(target, data=publish(client, rows), evaluators=evaluators,
                           client=client, max_concurrency=0, experiment_prefix=DATASET,
                           metadata={"mode": "fixture"})
        scores = [{r.key: r.score for r in item["evaluation_results"]["results"]}
                  for item in results]
    else:
        # Even with upload_runs=False the SDK may contact /info. Stay fully offline.
        scores = []
        for row in rows:
            outputs = target(row.inputs)
            scores.append({fn.__name__: fn(outputs, row.outputs) for fn in evaluators})
    failed = len(scores) != len(rows)
    for fn in evaluators:
        passed = sum(row.get(fn.__name__) == 1 for row in scores)
        print(f"{fn.__name__}: {passed}/{len(rows)}")
        failed |= passed != len(rows)
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
