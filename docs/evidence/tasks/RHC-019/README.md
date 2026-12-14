# RHC-019 · Driver licence OCR and compliance review

13 December 2026 · Passed locally on synthetic fixtures · FR-06, FR-20, BR-11, SEC-02 and SEC-04

The optional macOS OCR path runs Apple Vision through the [PyObjC Vision bridge](https://pypi.org/project/pyobjc-framework-Vision/). The [Day 34 training deck](../../../../../Week%207/Day34%20-%20LLM%20Deployment%20and%20Lifecycle/Day34_Deck_GenAI_14_LLM_Deployment_and_Lifecycle.pdf) covers OCR as a workflow step. Training Python exercises use `pypdf` for existing text layers. The repository search found no training exercise prescribing an image OCR library.

The initial wrapper trial gave a low confidence score on the synthetic identifier. The final adapter uses the direct Python bridge with dictionary correction disabled and a minimum confidence of 0.8. A lower score, an ambiguous or invalid field, or an unavailable engine produces manual review. The bounded subprocess receives the digest-validated text crop with no application credentials. Its raw output stays inside the local processor. The issuing timezone for the synthetic fixture is Asia/Kolkata.

| Synthetic case | Actual local OCR result |
| --- | --- |
| LC-55120 · D-55120 | Current expiry is valid. Identifier changed. Refer for review. |
| LC-55121 · Matching | Expiry and identifier checks passed. Authenticity remains unverified. |
| LC-55122 · Expired | Current expiry is past. Refer for review. |
| LC-55123 · Unreadable | The missing fields stay unknown. Refer for review. |

**Protected preview and access** · Tests verified that the masked output strips metadata, blacks out the text region and reduces the portrait region to a single colour. Anonymous or non-compliance readers cannot open the review. The MCP tool rejected a document from another review and rechecked assignment after OCR. Tests confirmed that responses and tool audits omit raw OCR and identifiers. No model was needed, and the review was read-only apart from tool auditing.

**Reproduction today.** The run below used the earlier ADM-02 compliance seed. The current one-command seed provisions ADM-01 with the Compliance grant. Use the [current account setup](../../../DEVELOPER_GUIDE.md#try-the-protected-case) for a fresh replay.

**Scope** · The one-command optional seed creates a separate ADM-02 compliance account and synthetic originals in restricted SQLite. The seeded Safety account keeps its grant. Frozen v4 files were not edited. Real documents, scanner variation, PDF OCR, Windows and Linux OCR, and the dedicated React review screen remain untested or outside this increment.

## Reproduction

Run from capstone. The [setup guide](../../../DEVELOPER_GUIDE.md#try-driver-licence-review) describes the optional package and local demo.

```sh
uv lock --project backend --check --offline
uv sync --project backend --locked --extra ocr
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error --tb=short
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/verify_pipeline.py -q -W error --tb=short
COPILOT_VERIFY_NATIVE_OCR=1 backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/test_compliance.py -q -W error --tb=short
backend/.venv/bin/python ci/smoke.py
backend/.venv/bin/python ci/verify_smoke.py
git diff --check
```

**Passed** · The locked dependency resolves 118 packages. The standard suite passed 237 tests and skipped the opt-in native test. The separate macOS compliance suite passed all five checks, including four end-to-end cases with real OCR. Eight v4 development checks also passed. The smoke drill blocked the intentional failure with exit 1 and accepted the corrected build with exit 0, digest `f7af27b27e819517ef7df31d2bcda27226d3c274822452a00297f2c341d71f51`. Anonymous access returned 401 in an isolated API check. Documentation links and whitespace checks passed.
