# RHC-017 · Protected model assistance and fallback

13 December 2026 · Passed offline · FR-04, NFR-04, SEC-03 and SEC-06

The [generation adapter](../../../../backend/app/services/generation.py) accepts two verified fare facts and renders a server-approved note chosen by the model. Amounts, citations, route measurements and approval requirements come from the existing application rules. One protected API test verifies that an unsupported question makes no provider call and revocation during a call suppresses the amount, citations and note.

| Evidence mode | Outcome |
| --- | --- |
| Scripted HTTP fixtures | Passed. Exercised primary success, timeout, service failure, rate limiting and recovery. The local request used the same facts without a hosted key. |
| Rules-only | Passed. Exercised unconfigured providers, both providers unavailable, an exhausted deadline, an exhausted hosted allowance, access denial and rejected output. The demo still returns its ₹100 recommendation with the same cited evidence. |
| Live OpenAI | Untested. Model, credentials and approved spend settings are open under Q-06. |
| Live local SLM | Untested. Local model and hardware are open under Q-06. |

The privacy assertions detected zero seeded markers in outgoing model facts, the accepted response and captured logs. Rejected provider bodies were not surfaced. The input projection has no raw chat, addresses, coordinates, identifiers or payment details. Usage and latency logs report metadata only. The provider spend limit is an estimate enforced per process, while actual cost and live latency remain unmeasured.

## Reproduction

Run from the capstone root. The v4 pipeline requires [local development data](../../../DATA_GUIDE.md).

```sh
uv lock --project backend --check --offline
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error --tb=short
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/verify_pipeline.py -q -W error --tb=short
backend/.venv/bin/python ci/smoke.py
backend/.venv/bin/python ci/verify_smoke.py
git diff --check
```

**Passed** · 213 regression tests and eight v4 checks. The v4 fare outcomes remained unchanged. The offline lock check resolved 113 packages. The scoped command initially named a nonexistent `tests/test_safety.py`. The full test run used the existing suite, including its safety coverage.

**Passed** · The smoke drill blocked the intentional failure with exit 1 and accepted the corrected build with exit 0. Corrected digest `8144b868cb6e1763ad2138730748946af2016f0355f76d328021cbc29a2131d7`. Local documentation links and whitespace checks also passed.

**Single-key follow-up** · Only `OPENAI_API_KEY` is read. The process environment takes precedence over the private dotenv file. The local provider uses no key. Generation and smoke tests passed with `backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/evidence/test_generation.py tests/test_smoke.py -q -W error --tb=short` (13 passed).

### Automatic offline fallback startup

**Passed** · PRD model fallback. From capstone, `backend/.venv/bin/python -m pytest -c backend/pyproject.toml -q --tb=short tests/evidence/test_local_slm.py tests/evidence/test_generation.py` passed 25 tests with fixtures, including shutdown, missing runtime, existing listener and rules-only behaviour. **Failed** · Optional LangSmith summary export during tests. **Passed** · After stopping both services, `npm run api` from frontend started the API and local Qwen. With OpenAI disabled, synthetic Safety and Payment drafts passed output checks in 2447 ms and 682 ms. **Untested** · Live OpenAI, intentionally disabled for this offline check.

### Incident grouping and rider drafts

**Failed** · Synthetic OpenAI checks returned HTTP 400 for reply temperature and grouping messages. **Passed** · After omitting the OpenAI temperature override and explicitly requesting JSON for groups, the generation adapter accepted both synthetic outputs from gpt-6-luna (1161 ms draft, 1319 ms grouping) and, separately, local Qwen with OpenAI disabled (1138 ms draft, 237 ms grouping). The UI health proxy returned HTTP 200 after API restart. **Passed** · `backend/.venv/bin/python -m pytest -c backend/pyproject.toml -q --tb=short tests/evidence/test_generation.py tests/operations/test_incident_analysis.py tests/security/test_guardrails.py` with monitoring disabled, 47 fixture tests including rejection and rules-only paths. **Untested** · Original browser selections.
