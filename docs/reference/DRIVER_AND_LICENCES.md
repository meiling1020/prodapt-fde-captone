# Driver records and licence review

[Developer index](../DEVELOPER_GUIDE.md)

Run commands from the capstone directory unless specified.

## Try the Driver views

1. Rerun `npm run seed` with the API stopped if the current local database is missing the sample records or the zone catalogue. The seed loads both and preserves existing passwords.
2. Sign in as **D-100**. **My trips and earnings** shows trip count, trips with earnings and recorded earnings by currency above the table. The table lists **T-401**, **T-403** and **T-404**, including pickup and drop-off zones and UTC times.
3. The **Earnings** column shows the matching entries **E-401**, **E-403** and **E-404** for **INR 320.00**, **INR 240.00** and **INR 376.00** respectively. Trips without earnings remain visible. The table displays both IDs as plain text.
4. To open a detail directly, append `?trip=T-401` or `?earning=E-401` to the RideDesk URL. Changing the reference to **T-402** or **E-402** shows **Record unavailable.**, the same message shown for a missing reference.

See the [Driver API and ownership checks](#read-driver-records).

## Read Driver records

- `GET /driver/trips` lists the signed-in Driver's published trips. `GET /driver/trips/{trip_id}` returns one trip with its ID, permitted coarse zones and UTC pickup and drop-off times.
- `GET /driver/earnings` lists the signed-in Driver's earnings. `GET /driver/earnings/{earning_id}` returns one entry with its ID, trip ID, exact decimal amount as text and currency. Ownership comes from the linked published trip. The sample uses a recorded amount from [synthetic fixtures](../../data/samples/driver_records.json).
- Use a Driver session over HTTPS. A different Driver's reference and a missing reference both return HTTP 404 with `Record unavailable.`. Each denied lookup records the actor, resource type, reason and timestamp in the protected `access_audit` table. The supplied reference stays out of the audit record. Review denials from [Audit](ACCESS_AND_AUDIT.md#review-the-audit-trail).

## Try driver licence review

![The Compliance reviewer checks local OCR output for identifier match and current expiry, then records an evidence-versioned decision.](../images/licence-compliance-review.svg)

Licence OCR uses [LiteParse with OCRia-nano](https://developers.llamaindex.ai/liteparse/guides/ocria-nano/) on the local CPU. The [standard seed](API_AND_REGIONS.md#try-the-protected-case) creates four restricted synthetic licence reviews.

Install the optional dependency and download the model and runtime once from the capstone root. The worker reads this private, ignored directory and runs OCR locally during a review.

```sh
uv sync --project backend --locked --extra ocr
LITEPARSE_MODEL_DIR="$PWD/.runtime/liteparse-models" backend/.venv/bin/lit models pull ocria-nano
```

If the review reports **OCR unavailable**, check the dependency and model files, then restart the API and reopen the review. An unreadable crop goes to human review independently of missing OCR dependencies.

Sign in as **ADM-01** in the browser, then open **Licence reviews** and choose a review to open its findings next to the list on desktop. The same-origin `/api/compliance` route lists assigned reviews. Open `/api/compliance/LC-55120` for a changed identifier, `LC-55121` for a matching renewal, `LC-55122` for an expired current licence with no prior document, and `LC-55123` for a missing current document. Each response lists the available protected document references. The protected API serves masked previews at routes such as `/api/compliance/LC-55120/documents/DOC-C01-current/preview`. An assigned Compliance Admin with licence unmask permission can select **Reveal licence** to see the available current and previous images for 15 seconds. Each image shows its OCR status and any readable licence number and expiry below it. **Hide licence** clears the images and their OCR results. The server records the fixed `verify_licence` purpose and separate reveal outcomes.

The assigned Compliance Admin can select **Approve** or **Reject** at the bottom of the details panel. **Approve** requires passing checks, as in **LC-55121**. **Reject** can record an adverse decision when the evidence is mismatched or incomplete. The server checks the current evidence version and accepts one decision per version. The protected Audit feed shows the review ID, reviewer, decision and time. Driver status, refunds and suspensions follow their existing workflows.

The seed checks each JPEG against the [licence manifest](../../data/samples/licences/manifest.json). The masked preview uses a fixed placeholder with no pixels from the JPEG. The approved reveal returns a metadata-free PNG of the sample. Only the ID and expiry bands enter local OCR. MCP returns an opaque identifier token and readable dates to the assigned Compliance Agent. The review response shows expiry, mismatch and uncertainty. The prior licence can be expired when a renewal is valid. The current expiry is inclusive in Asia/Kolkata.
