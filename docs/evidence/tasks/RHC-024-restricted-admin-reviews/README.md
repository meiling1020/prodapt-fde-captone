# RHC-024 · Restricted review screens

**14 December 2026 · FR-09, FR-10, SEC-05, SEC-09**

- The Safety workbench exposes claim and acknowledgement as separate writes. An active assigned reviewer keeps ownership. An eligible Admin can claim a report with no eligible owner. Both writes preserve the original queue receipt and deadline.
- The Licence reviews screen lists only assigned reviews. It shows expiry, review findings and masked images. Approval screens show only allowed proposals and use the server-bound version for independent decisions, execution and reversal.
- Reveal requires a matching unmask grant, assigned resource, allowed purpose, authenticated session and a same-origin browser request. The visible value is transient. The audit keeps the outcome and safe metadata without the identifier. The phone demo is available only on the synthetic TKT-202 fixture. Licence reveal needs a readable current synthetic document. Masked previews remain available independently of OCR.

## Verification

- **Passed** · `backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error --tb=short`. 259 passed, one skipped. Included denied and successful reveals, claiming with no owner, an inactive owner or a revoked grant, acknowledgement retries, reviewer audit references, original deadline preservation and the release-independent S1 checks.
- **Passed** · `npm run build` and `npm test` from `frontend/`. Chrome exercised Safety acknowledgement, synthetic phone reveal and hide, masked licence evidence, independent refund and suspension approval and simulation, and refund reversal with isolated accounts.
- **Untested** · Fresh native macOS OCR for this task. The licence reveal test used an offline OCR fixture. Hosted deployment, real notifications and real account or payment changes were outside this run.

### Native OCR follow-up · 14 December 2026

- The backend virtual environment lacked the optional Apple Vision bridge. Installed the locked dependencies with `uv sync --project backend --locked --extra ocr` and added the extra to the README quick start.
- Baidu’s Unlimited-OCR-2 uses direct CUDA calls in its published inference code. Kept the local Apple Vision path on this arm64 Mac. [Model instructions](https://huggingface.co/baidu/Unlimited-OCR-2#transformers) · [Upstream model code](https://huggingface.co/baidu/Unlimited-OCR-2/blob/main/modeling_unlimitedocr.py)
- **Passed** · `COPILOT_VERIFY_NATIVE_OCR=1 backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/reviews/test_compliance.py -q -W error --tb=short` passed all five tests outside the restricted runner. The native API check covered changed, expired, unreadable and matching synthetic documents. The restricted runner hit the OCR timeout.

### LiteParse OCRia-nano follow-up · 14 December 2026

- Replaced Apple Vision with LiteParse 2.23.4 and OCRia-nano 1.5.0. The worker processes the restricted licence crop locally and keeps its one-page PDF in memory. The API extracts only the labelled licence number and expiry, with the existing masking and reveal controls. Ambiguous, unreadable or unavailable OCR goes to manual review.
- **Passed** · `LITEPARSE_MODEL_DIR="$PWD/.runtime/liteparse-models" backend/.venv/bin/lit models pull ocria-nano` provisioned the model and ONNX Runtime 1.31.1 for Apple Silicon under the ignored `.runtime/` directory.
- **Passed** · `COPILOT_VERIFY_LITEPARSE_OCR=1 backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/reviews/test_compliance.py tests/reviews/test_review_screens.py -q -W error --tb=short`. All 9 tests passed, including local OCR on matching, changed, expired and unreadable synthetic licences.
- **Passed** · `uv sync --project backend --locked --offline --extra ocr` followed by `COPILOT_VERIFY_LITEPARSE_OCR=1 backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error --tb=short`. All 260 tests passed with local OCR enabled.
- **Untested** · The running API and browser session still need a live Licence reviews check after restarting the API.

### Masked licence previews · 14 December 2026

- Replaced the solid redaction blocks with labelled masks. The current and prior previews use equal columns on desktop. The authorised reveal displays only the current licence number below the previews.
- **Passed** · 28 focused backend checks with local OCR enabled. Changing every protected pixel produced the same preview, including its labels.
- **Passed** · `npm run build` and `npm test` from `frontend/`. The browser check confirmed both masked PNGs decoded and displayed at equal widths. The initial run could not start its temporary HTTPS server in the restricted runner. The rerun with local server access passed.
- **Untested** · The user's running API session was left in place. Restart it and reopen the licence review to load the new previews.

### Current synthetic licence reveal · 14 December 2026

- An assigned Compliance Admin with the licence-unmask grant can request the current seeded synthetic image and the OCR result in one same-origin action. The response is marked `no-store`. Separate audit rows record the image and number outcomes. Close the reveal with **Hide licence**, switch tabs or wait 15 seconds.
- **Passed** · `COPILOT_VERIFY_LITEPARSE_OCR=1 backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error --tb=short`. All 261 tests passed. Coverage includes role and browser checks, denying an unapproved document source and manual image inspection when OCR is unreadable.
- **Passed** · `npm run build` and `npm test` from `frontend/`. Chrome opened the reveal, decoded the current image, confirmed the prior preview stayed masked and removed the revealed image with **Hide licence**.
- **Untested** · The running demo API was left in place. Restart it to load the new reveal response.
