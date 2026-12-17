# RHC-036 · Candidate verification

**16 December 2026 · EV-01, EV-07, FR-18** · [Release notes](../../../release.md) · [Scope](../../../scope.md) · [Evidence index](../../index.md)

## Staged verification

**Passed locally on 16 December 2026.** The [promotion ledger](../RHC-030-release-gates-and-staging/promotion-runs.json) identifies the final corrected functional run `1495a8b38f42475ca5ee32d98ace5d24`. The manifest, tested ZIP and staged ZIP share SHA-256 `a444babe2ba17ab8283c1df9aa17616839a2191e43d531d66760716fbbef3840`. ZIP integrity checks passed. All 206 members matched the files at `cf11d482` byte for byte.

The documentation is a companion to the source ZIP. The only member that differed from the pushed revision `bb261551` was the draft-label path in `scripts/evaluation/evaluate_safety_random_forest.py`. That change affects the evaluation fingerprint. The promotion result applies to `cf11d482` only.

| Checklist item | Verification |
| --- | --- |
| Architecture and ADRs | The ZIP contained all 17 implementation files referenced by the [eight ADRs](../../../ADR.md) and all five linked from the [architecture](../../../ARCHITECTURES.md). The prototype uses SQLite and a single backend. Regional isolation, capacity and retention at production scale remain design work. |
| Scope and risks | The [scope matrix](../../../scope.md) includes all twelve advanced capabilities. [Release notes](../../../release.md) cover workflow checks, simulated effects, exceptions, proposed risk owners and closure actions. |
| Setup and startup | Installed the locked Python environment with OCR from cache. Both health checks and the MiniLM incident test passed. The offline npm install, TypeScript check, production build and one isolated Chrome workflow passed. The browser test started the local services and seeded a temporary database. |
| Backend | The first OCR-enabled run in the existing environment passed 532 tests and skipped the MiniLM case. After providing the cached encoder, that case passed separately. The fresh locked run with both assets passed **533 tests with no skips**. |
| Dataset | The staged generator rebuilt 99,541 records using the two original raw directories. All ten dataset tests passed. The manifest matched the SHA-256 in [data reproduction](#data-reproduction) and the promotion ledger. |
| Gate evidence | The [local pipeline](../RHC-030-release-gates-and-staging/README.md) recorded 188 functional tests, six security checks and seven quality checks. This verification reused the recorded provider reviews without new model calls. The earlier image-test process failure remains unexplained. |
| Remaining limits | Hosted promotion is untested. EV-02 is blocked until the panel supplies the actual pack. EV-08 requires a timed demonstration. Earlier load and fault-injection measurements retain their original scope. |

### Repeat the staged checks

Extract the verified ZIP into an empty directory. Supply the raw inputs described below and provision [OCRia-nano](../../../reference/DRIVER_AND_LICENCES.md#try-driver-licence-review) and [MiniLM](../../../reference/POLICY_SEARCH.md) under `.runtime/`. Use the frontend and data commands below. The staged rerun used a separate Python environment and locally cached packages.

```sh
UV_PROJECT_ENVIRONMENT="$PWD/.runtime/locked-python" uv sync --project backend --locked --extra ocr --offline
PYTHONPATH=backend LANGSMITH_MONITORING=false COPILOT_VERIFY_LITEPARSE_OCR=1 .runtime/locked-python/bin/python -m pytest -c backend/pyproject.toml tests tests/evaluation.py -q -W error -rs --tb=short
```

## Historical verification of 18c80748

The source was exported with `git archive 18c80748 .` from the capstone directory and extracted into an empty directory. The export excluded working-tree changes, private reviews and runtime state. The machine supplied Python 3.14.7, Node 26.7.0, npm 11.19.0, Chrome and package caches. Run the commands below from the extracted capstone root.

## Setup and regression

Provision [OCRia-nano](../../../reference/DRIVER_AND_LICENCES.md#try-driver-licence-review) after the Python install and before the OCR-enabled test run.

```sh
uv sync --project backend --locked --extra ocr
(cd frontend && npm ci --offline --no-audit --no-fund)
(cd frontend && npm run build && npm run seed && npm test)
COPILOT_VERIFY_LITEPARSE_OCR=1 backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error --tb=short
```

- **Passed** locked Python setup after the initial offline cache lacked PyArrow. The npm install used a populated cache. Use the [quick start](../../../../README.md#quick-start) for an empty npm cache.
- **Passed** TypeScript, production build, demo seed and one Chrome workflow. Seeding used a temporary database and unique generated passwords. The browser test started isolated HTTPS API and Vite servers. Interactive password entry and default-port startup were **untested**.
- **Failed** the first OCR run with 398 passes and one unreadable licence case. The optional dependency alone does not include [OCRia-nano weights](../../../reference/DRIVER_AND_LICENCES.md#try-driver-licence-review). **Passed** all 399 tests after supplying the existing local model directory.

## Data reproduction

Provide the original NYC TLC and Bitext inputs using the [source list](../../../DATA_GUIDE.md#generate-the-local-dataset). This run reused the raw directories and generated a fresh output. [Schema extensions](../../../DATA_GUIDE.md#schema-extensions) describe the local tables.

```sh
PYTHONPATH=backend backend/.venv/bin/python -m scripts.datasets.build_operations_dataset
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/verify_operations_dataset.py -q -W error --tb=short
```

**Passed** nine checks. The January 2026 export with seed `20261212` reproduced the original manifest SHA-256 `97cf41db6bb4af6f6e397b308a7ad41a75f61be8ff3cc6f5ff016daebcbcb70c`. All [PRD §8](../../../PRD.md#8-dataset-requirements) categories met their volume targets. The 99,541 rows are 459 below the approximate 100,000 target.

| Source or fixture | Count |
| --- | ---: |
| Trips, split chronologically | 32,000 development and 8,000 holdout |
| Zones, riders and drivers | 265, 4,000 and 2,000 |
| GPS plans and samples | 2,000 and 29,958 |
| Support contacts | 20,000 |
| Alerts across five incidents | 600 |
| Safety reports, licences and policies | 300, 200 and 20 |
| Tariffs, payment events, policy questions and privacy probes | 60, 66, 70 and 2 |

## Security

After [scanner provisioning](../RHC-028-security-and-privacy-checks/README.md#run-locally), run with access to the Python and npm advisory services.

```sh
UV_PYTHON=3.14 backend/.venv/bin/python ci/security.py --output .runtime/036-security
```

**Passed** all six checks on the independently recomputed source fingerprint `sha256:369a0f6faa5f29f46ae870ab55deceffb692681825a8cc6e525d63ba462d6a7d`. This differs from the earlier working-tree audit because the export excludes pending frontend edits.

[Static analysis](static-analysis.json) · [Dependencies](dependencies.json) · [Secrets](secrets.json) · [Leakage](leakage.json) · [Access denials](access.json) · [Image masking](image-masking.json)

The dependency audit found zero advisories across 83 Python and 74 npm packages. Four low static findings retain the [review dispositions](../RHC-028-security-and-privacy-checks/README.md#current-local-result), including the MiniLM padding symbol. All three seeded leak counts were zero.
