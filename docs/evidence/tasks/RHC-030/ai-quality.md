# AI quality gate

The private replay uses [PRD §10](../../../PRD.md#10-ai-quality-and-evaluation) thresholds. It runs the current application against the pinned operations holdout, checks its digests, and scores independently reviewed Safety and provider evidence. The report keeps the archived severity measurement as a diagnostic and retains archived S1 timing as a mandatory check.

## Run on the approved local machine

Use a clean checkout of the exact commit to be verified, with the locked backend and the local OCR model provisioned. Keep the operations export and evidence directories outside version control. Use the approved manifest digest already recorded for the freeze. The file layout and review schema are documented in [RHC-029](../RHC-029/README.md) and the [provider review schema](../RHC-029/provider-review.schema.json).

```sh
PYTHONPATH=backend backend/.venv/bin/python -W error -m ci.quality replay \
  --dataset /path/to/protected/ride-hailing-operations \
  --manifest-sha256 "$APPROVED_MANIFEST_SHA256" \
  --evidence-dir /path/to/private/quality-evidence \
  --output .runtime/quality-private.json \
  --attestation .runtime/quality-attestation.json
```

The detailed report stays local. The separate attestation covers the commit, source and dataset digests, the detailed report hash, and statuses for all seven required checks. Choose a new attestation filename for each replay. Exit 1 records a failed or blocked release when the replay completes.

An authorised reviewer verifies the private evidence before signing the exact attestation bytes with their dedicated Ed25519 SSH key. Keep the private key on the approved machine.

```sh
ssh-keygen -Y sign -f "$QUALITY_SIGNING_KEY" -n ridedesk-quality .runtime/quality-attestation.json
```

An administrator publishes these repository variables under **Settings → Secrets and variables → Actions**. Each release candidate needs a fresh signed result. For a pull request, evaluate the exact merge commit that Actions checks out.

| Variable | Value |
| --- | --- |
| `RHC_QUALITY_PUBLIC_KEY` | The authorised signer's OpenSSH public key, using the `ssh-ed25519` prefix and key body only |
| `RHC_QUALITY_MANIFEST_SHA256` | The approved frozen manifest digest |
| `RHC_QUALITY_ATTESTATION` | Contents of `quality-attestation.json` |
| `RHC_QUALITY_SIGNATURE` | Contents of `quality-attestation.json.sig` |

GitHub Actions verifies the signature, commit, source fingerprint and manifest digest before reading the statuses. Staging requires every check to pass. The verifier uploads only the aggregate. It uses the authorised reviewer's signature as the evidence of the protected replay and reviews.

## Baseline results on `579a073f`

- The latest private replay passed all 50 fare disputes and all 25 archived S1 routing checks.
- The scoped extractive replay covered all 50 answerable questions, supported all 75 claims and declined all 20 unsupported questions. Local OCR also passed.
- Archived exact severity remains 67/100. An unseen, independently labelled acceptance cohort is still needed.
- The OpenAI and local SLM free-text reviews remain untested. Fixture results and extractive results cannot satisfy these checks.

### Hosted verification and the updated candidate

The [hosted baseline run](https://github.com/meiling1020/prodapt-fde-captone/actions/runs/49718762497) reported `missing_signed_quality_evidence`. The local replay of the same revision passed disputes, archived S1 routing, extractive citations and OCR. Independent Safety review was blocked and both provider reviews were untested. An unsigned local summary was generated for diagnosis.

The [Safety development follow-up](../RHC-029/README.md#recent-safety-development-evidence) records the updated intake rules and offline evaluations. Keep the archived severity score as a regression diagnostic. A release attestation still requires a new independently labelled acceptance cohort, completed OpenAI and local SLM reviews, and the authorised reviewer's signature for the exact commit that Actions checks out.
