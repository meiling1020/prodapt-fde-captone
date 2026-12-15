# RHC-019 · Driver licence OCR and compliance review

## JPEG sample refresh · 14 December 2026

- The [versioned manifest](../../../../data/samples/licences/manifest.json) seeds four JPEGs across four reviews. LC-55120 compares a changed identifier, LC-55121 compares a matching renewal, LC-55122 has an expired current licence with no prior document, and LC-55123 has only the prior document. The expected field file is used by the tests.
- Local OCR receives the ID and expiry bands. The masked preview contains no source pixels. The audited current-document reveal converts the synthetic JPEG to a metadata-free PNG. A prior-only review has no reveal button.
- **Passed** · A SQLite backup upgrade moved the four reviews from eight old documents to six new documents. A second seed changed no rows, unrelated table contents matched the backup, and foreign keys passed. The same licence-only update was applied to the configured local database.
- **Passed** · `COPILOT_VERIFY_LITEPARSE_OCR=1 backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error --tb=short`. All 288 backend tests passed, including the real LiteParse OCR checks.
- **Passed** · `npm run build` and `npm test` from `frontend/`, and `backend/.venv/bin/python ci/smoke.py` from the project root. Chrome checked both masked previews, the audited current image reveal, and the absence of a reveal control for the prior-only review.
- **Passed** · After the local API restart, ADM-01 read all four updated reviews through RideDesk. Local OCR returned the expected dispositions and the masked preview was a metadata-free 1440 × 960 PNG.

## Licence review layout

- On desktop, the licence list stays to the left of the selected review. On narrow screens, the panels stack. The details show OCR and expiry findings, with the audited current-image reveal available to entitled reviewers.
- **Passed** · `npm run build` and `npm test` from `frontend/`. Chrome checked the desktop and narrow layouts, confirmed the two masked previews were absent, and exercised current-image reveal, hide and the prior-only review.

## Current and previous licence reveal

- **Reveal licence** shows the available current and previous images for 15 seconds. **Hide licence** clears both images and the current OCR identifier. The server checks the assignment and both documents again before committing separate audit entries and returning the images.
- **Passed** · All 289 backend tests, with local LiteParse OCR enabled. The reveal checks covered both image audit entries, a previous-only review, and denial without image data when the previous document changed mid-request.
- **Passed** · The frontend build and Chrome workflow covered the two-image reveal, Hide licence and the previous-only review. The running local API and frontend served the updated reveal after restart.

## Human licence approval

- Reveal uses the sole valid purpose for the requested evidence and records that purpose in Audit. The reviewer can approve at the bottom of a licence review once the checks pass.
- **Passed** · All 290 backend tests with local OCR. The approval regression denied an unauthorised operator, stale evidence and a failed comparison. A successful approval persisted once across retries, appeared in the protected audit feed and stopped applying after the licence evidence changed.
- **Passed** · The frontend build and Chrome workflow covered reveal without a dropdown, a disabled approval for a mismatched licence, and approval and reopen for the matching sample with local OCR.

## OCR results beneath revealed images

- The authorised reveal returns the parsed OCR status, identifier and expiry for each available image. It records the previous OCR result as a separate audit outcome. Hiding or timing out the reveal clears the fields along with the images.
- **Passed** · All 290 backend tests with local OCR, the frontend build and the Chrome workflow. The checks covered per-image result placement, unreadable OCR, a previous-only review, and denial without data when the evidence changed mid-reveal.

## Licence rejection

- **Approve** and **Reject** share one button group in the details panel. The backend records one human decision per evidence version, returns that same decision on a retry, and refuses the opposite decision for that version.
- **Passed** · The Chrome workflow checked equal-sized controls on one row, saved a rejection and reopened the review to confirm it persisted. It also exercised the approval path for the matching sample.
- **Passed** · All 291 backend tests with local OCR enabled. Rejection coverage includes an unassigned operator, a missing same-origin request marker, stale evidence, conflicting decisions and the protected audit entry.

## Licence decision and severity colours · 15 December 2026

- **Approve** uses green and **Reject** uses red. The controls share the same size and decision group.
- The Safety ticket list and selected ticket details use the same badge colours. S1 is red, S2 is orange and S3 is yellow. Severity codes stay visible in the badges.
- **Passed** · `npm run build` from `frontend/` after each colour change. The earlier Chrome decision replay verified equal button dimensions and saved decisions. The colour changes were verified in the shared component and stylesheet and built successfully.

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
