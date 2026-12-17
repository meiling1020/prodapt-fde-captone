# RHC-015 · Hybrid policy retrieval

[Current FR-07 coverage, index configuration and verification](operational-vectors.md)

## Historical ChromaDB verification

13 December 2026 · FR-07, BR-04 and SEC-09 · Passed locally

[Support](../../../../backend/app/agents/support.py) uses the [scoped MCP server](../../../../backend/app/tools/mcp_server.py) to [retrieve reviewed clauses](../../../../backend/app/services/evidence/search.py). ChromaDB 1.5.9 stores local vectors and rank-bm25 0.2.2 provides independent keyword retrieval. Both are locked in the [backend environment](../../../../backend/uv.lock).

## Results

| Check | Observed |
| --- | --- |
| Configured hybrid search | All ten development searches logged hybrid mode with real MiniLM and Chroma. Three refunds matched exactly, three had no refund and four required review. |
| Missing model | All ten searches logged BM25-only mode. Decisions and amounts matched again. C-101 retained its ₹100 recommendation and reviewed clause. |
| [Search tests](../../../../tests/evidence/test_search.py) | RRF ties and deduplication, policy boundaries and overlap, timeout, index reopening, stale vector removal, revocation during lookup and safety Admin exclusions passed. The small persistence test uses a stand-in encoder and real Chroma. |
| [Tool checks](../../../../tests/evidence/test_tools.py) | Five authorised Support tools. A caller-supplied trip on policy search was denied. |
| [Offline pipeline](../../../../tests/verify_pipeline.py) | Predictions precede development label reads. Both modes returned the five reviewed fare clauses on decisions with amounts. Related results stayed within permitted sources. |

## Reproduce

Follow the [setup guide](../../../reference/POLICY_SEARCH.md#hybrid-policy-search) and prepare [v4 development inputs](../../../DATA_GUIDE.md). Run from the project root.

```sh
uv sync --project backend --locked
PYTHONPATH=backend backend/.venv/bin/python -m app.services.evidence.search
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/evidence/test_search.py tests/evidence/test_tools.py tests/tickets/test_dispute.py tests/verify_pipeline.py -q -W error --tb=short --log-cli-level=INFO
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error --tb=short
backend/.venv/bin/python ci/smoke.py
backend/.venv/bin/python ci/verify_smoke.py
git diff --check
```

**Passed** · Dependencies were installed with `uv add --project backend "chromadb>=1,<2" "rank-bm25>=0.2.2,<1"`. MiniLM produced 384 dimensions. The 42 focused and 177 regression checks overlap. Smoke passed. The intentionally broken copy exited 1 and the corrected copy exited 0 with digest `d36601b86ae84706b16eea1a2d2f5a4f7f54b01ff8bf8e9d7f22350f5288f5fe`.

**Failed then corrected** · Python 3.14 promoted a Chroma import deprecation to an error. Only that specific Chroma warning is filtered during import. A standalone offline harness imported AnyIO before pytest could initialise. The missing-model run now uses a normal pytest parameter and a temporary path.

**Limits** · The live tool handles the assigned fare workflow. The generic resolver tests explicit local overrides and global fallback. The meter accepts only the demo and reviewed NYC tariffs. Related search is internal and ranks coarse case and incident summaries. No free-text search UI, production load, hosted model, local generative model or holdout evaluation was tested. Ranking quality on unseen questions remains open.

### Shared retrieval settings · 17 December 2026

**Passed** · PRD policy retrieval and incident analysis. Both local configuration files loaded `TOP_K=3` and `THRESHOLD=0.7`. Each branch can rank 12 candidates before fusion. Workbench replies evaluate the best verified clause. The same cutoff governs semantic incident suggestions and ticket clustering. Exact membership and Safety routing remain independent.

**Failed then corrected** · The initial run had 181 passes and one MiniLM paraphrase assertion expecting the former 0.60 cutoff. The regression now checks both outcomes. In this fixture two tickets qualified at 0.60 and one at 0.70. The corrected run passed 187 tests including isolated provider fixtures, rules-only fallback, threshold boundaries and MiniLM. From capstone in zsh, run

```sh
PINECONE_API_KEY='' LANGSMITH_MONITORING=false RHC_LANGSMITH_MONITORING=false backend/.venv/bin/python -m pytest -c backend/pyproject.toml -q --tb=short tests/evidence/test_{search,quality_gate,policy_pdfs,generation}.py tests/security/test_{access,guardrails}.py tests/operations/test_{ticket_clusters,incident_analysis}.py tests/reviews/test_actions.py tests/tickets/test_intake.py
```

**Passed** · After restarting with `npm run api` in frontend, the API, UI health proxy and local Qwen endpoint responded with HTTP 200. **Untested** · Live OpenAI, Qwen inference and Pinecone calls were outside this configuration check. No claim of calibrated relevance at the shared cutoff.
