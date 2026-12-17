# RHC-008 · How the operations dataset works

A public NYC trip supplies the time, zones, distance and base fare. The generator adds synthetic people, support contacts and evidence so the copilot can investigate cases without using a real rider's identity or complaint history. The default run produces **40,000 trips within 99,541 input records**. A trip can contribute several records, including one record per GPS observation.

[Verified counts and commands](README.md) · [Decision history](DECISIONS.md) · [Run summary](summary.json)

## From public trips to a testable sample

The [builder](../../../../scripts/datasets/build_operations_dataset.py) starts with January 2026 NYC TLC trips and seed `20261212`. The [sampler](../../../../scripts/datasets/operations_data.py) checks pickup month in New York local time before converting timestamps to UTC. It excludes unusable zones, missing fields, impossible time ordering and invalid distances or fares before calculating demand.

Each eligible row belongs to one of 72 combinations of pickup demand, peak hours, weekday or weekend, distance and fare. For example, a 3-mile, $20 trip from a high-demand zone on Monday at 08:00 falls into the high-demand, peak, weekday, medium-distance, middle-fare group. The sampler rounds proportional quotas down, gives each populated group at least one place and adjusts the most underrepresented or overrepresented groups until the total reaches 40,000. It draws distinct row positions and reads the selected trips in Parquet row groups. This preserves rare combinations without loading every trip as a Python object.

The builder sorts the sample by pickup time and trip ID. All trips at or after the 32,001st pickup timestamp go into holdout, including ties. The verified run produced 32,000 development trips and 8,000 holdout trips. The cutoff can shift with the seed. The split tests later January pickups and provides no evidence of performance across seasons.

## Follow one fare dispute

1. The builder assigns a synthetic rider and driver from the trip's split. It selects support wording from a separate Bitext pool for each split.
2. For a selected dispute, the builder links the ticket, planned route, simulated GPS observations, fare inputs and payment events by trip ID. The TLC base fare serves as a proxy. The generated route and refund scenario are synthetic.
3. Routine traces use the shortest interval that fits the point budget, 57 seconds in this run. Selected investigations retain four-second observations. Intentional gaps allow the workflow to exercise human review when evidence is incomplete.
4. The builder stores expected decisions and amounts under `evaluation/`. The [dataset checks](../../../../tests/verify_operations_dataset.py) reconstruct the evidence and compare results with those answers across 10 development and 50 holdout disputes.

The same build creates safety reports, licence documents and policy examples. Development also contains five simulated incidents. The manifest counts input JSONL rows once, excludes answer keys and records file hashes. The builder publishes the staged export only if the total falls between 95,000 and 105,000.

## What reaches SQLite

The existing `--import` command delegates to the [development importer](../../../../scripts/datasets/import_operations_dataset.py). It checks the dataset version, verifies the files it consumes and checks the source zone files. Its explicit list includes shared zones and policies plus development evidence. Holdout records, answer keys and privacy probes stay outside this import.

The importer resolves trip links for safety reports first and submits those reports before ordinary batches. It then ingests the remaining sources, creates dispute records only for matching fare tickets and drains pending events. The [offline replay check](../../../../tests/verify_pipeline.py) exercises the development import in a temporary database. The [data guide](../../../DATA_GUIDE.md#import-development-data) covers local use.
