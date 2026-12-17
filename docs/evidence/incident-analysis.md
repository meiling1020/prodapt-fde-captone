# Hybrid incident analysis verification

This change supports [FR-02, FR-07 and FR-09](../PRD.md) for incident grouping, retrieval and the board.

**Passed** on 16 December 2026 with 88 backend checks from the capstone directory.

```sh
LANGSMITH_MONITORING=false backend/.venv/bin/python -m pytest -c backend/pyproject.toml -q -W error --tb=short tests/operations/test_incident_analysis.py tests/operations/test_incidents.py tests/evidence/test_generation.py tests/evidence/test_search.py tests/security/test_privacy.py tests/operations/test_payments.py tests/operations/test_regions.py
```

- **Passed** with local MiniLM on an isolated synthetic payment incident. Hybrid search suggested two tickets including the long-wait paraphrase. Keyword search alone suggested one.
- **Passed** with offline provider fixtures for OpenAI abstention, local backup after a provider error, unsupported output rejection, stale evidence, access revocation and seeded privacy checks.
- **Passed** with rules alone for an unknown signal without supporting evidence. The result requested human review.
- **Passed** from `frontend/` with `npm run build` and `npm test`. Chrome exercised analysis and hiding the results with generation disabled.
- **Untested** with live OpenAI and local generation providers to avoid external calls and spend. These checks do not measure production precision or recall.

## Shared model configuration · 16 December 2026

**Passed** local configuration and fallback checks for FR-02 and FR-09. Incident analysis and grouping now use the same `OPENAI_MODEL` and `LOCAL_SLM_MODEL` as chat, replies, fare and safety assistance. Chat retains its own spend allowance. See [model settings](../reference/BACKEND_AND_MODELS.md#optional-model-assistance).

With hosted access disabled, the first synthetic map incident reached the four-second deadline and returned rules only. A warm retry with the same deadline received an accepted local Qwen response in 751 ms. This single check does not establish latency percentiles or model quality. Live OpenAI was **untested**.

**Passed** 529 backend and dataset checks and one Chrome workflow. The browser fixture disables both providers.

```sh
LANGSMITH_MONITORING=false OPENAI_MODEL='' LOCAL_SLM_MODEL='' COPILOT_VERIFY_LITEPARSE_OCR=1 backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests tests/verify_operations_dataset.py -q -W error --tb=short
(cd frontend && npm test)
```

## Dedicated local model endpoint · 16 December 2026

- **Passed** · `LANGSMITH_MONITORING=false COPILOT_VERIFY_LITEPARSE_OCR=1 backend/.venv/bin/python -m pytest -c backend/pyproject.toml -q -W error --tb=short tests` ran 531 tests. The provider fixtures verified the dedicated loopback URL, omission of hosted request fields from the local payload, fallback and output validation.
- **Passed** · The final health and generation checks ran 24 tests. The setup links, port and `git diff --check` passed.
- **Failed initially, passed on retry** · The training environment's Hugging Face Hub version was incompatible with its installed Transformers. With a compatible version from the local cache, a temporary server ran the original Qwen checkpoint at `127.0.0.1:8767/generate`. The backend accepted a generated note for a synthetic fare dispute. The legacy route was unavailable and a hosted-only request field was rejected. No dependencies were changed in the training environment.
- **Untested** · Live OpenAI and local generation for the other workflows. Those paths used test fixtures.

## Generated analyst brief · 17 December 2026

**Passed** — 94 generation, incident, privacy and regional checks ran from the project directory.

```sh
PYTHONPATH=backend LANGSMITH_MONITORING=false backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/evidence/test_generation.py tests/security/test_privacy.py tests/operations/test_regions.py tests/operations/test_{incident_analysis,incident_feeds,incidents,grouped_tickets,ticket_clusters}.py -q --tb=short
```

**Passed** — The frontend build and browser regression covered a simulated local recommendation and the absence of AI guidance in rules-only mode. The OpenAI fixture exercised evidence references, unsupported output rejection, abstention and access rechecks. Live OpenAI was **untested**.

**Local Qwen** — Early formatting trials failed validation. An initial ten-incident pass accepted two briefs. A separate cold-start check returned rules only while Qwen loaded. After warm-up, the final local generation path accepted 9 of 10 synthetic incidents using keyword retrieval with hosted search and OpenAI disabled. Bengaluru returned five briefs and NYC returned four. The NYC pricing response inferred increased demand without supporting data and was rejected. Rules remained available. The same cases informed prompt development, so this measures output acceptance on the demo set only. Independent factual accuracy and recommendation quality remain **untested**.
