# RHC-008 · Data generation decisions

[Current implementation and reproduction steps](README.md) · [Decision register](../../../CLIENTS.md)

The four versions below describe earlier experiments. Their counts and test results belong to those builds. Git revision `886a65f7` preserves the original task notes, commands and limitations. The current export uses a separate version name, `operations-v1`.

## v1

**12 December 2026 · Establish a reproducible baseline.** January 2026 NYC trips and synthetic records produced 99,559 rows with seed `20261212`. Rebuilding in a different directory reproduced all 244 files byte for byte. Seven dataset checks, 90 regression tests and the smoke check passed. This established repeatability but left a need for an independent test period.

[Baseline summary](v1-summary.json)

## v2

**RHC-008A · Reserve a later month for testing (A-24).** To keep tuning separate from evaluation, the sampler drew 12,000 candidates per New York pickup month and retained 10,000. October 2025 and January, April and July 2026 supplied 40,000 development trips. October 2026 supplied 10,000 test trips. After shuffling the test trips, the first 50 became disputes and the next 100 became safety cases. The remaining 9,850 had no individual outcome label. The build contained 109,495 rows. Random selection missed some rare combinations each month.

[Monthly split summary](v2-summary.json)

## v3

**RHC-008B · Cover rare trip combinations (A-25).** The sampler allocated each month's quota proportionally across pickup demand, time of day, day type, distance and fare, reserving one trip for each populated combination. Coverage rose from 65–66 of 72 combinations per month to all 360 month-by-combination cells. The NYC split stayed at 40,000 development and 10,000 test trips. Three Bengaluru fixtures remained separate. The build contained 109,258 rows. Eighteen focused checks and 113 regression tests passed.

[Stratified sample summary](v3-summary.json) · [Monthly allocations before and after stratification](v3-allocation.csv)

## v4

**RHC-008C · Make disputes independently reconstructable.** Four development disputes lacked matching payment histories. The 50 test disputes lacked GPS evidence and exposed precomputed fares. The revision preserved the v3 trip files byte for byte and kept the same test dispute trip IDs. It linked routes, GPS observations, fare inputs, payments and partial credits, included missing evidence and detour controls, and separated answer keys from inputs.

| Historical split | Refund | No refund | Human review |
| --- | ---: | ---: | ---: |
| Development | 3 | 3 | 4 |
| Test | 15 | 15 | 20 |

The build contained 2,050 route plans and 39,200 GPS points within 112,901 records. Thirty dataset checks and 117 regression tests passed. The original manifest SHA-256 was `acf487b25c61159804661ac35d7bccc395d2b130f2bf5a95ac5f93adb4ca9444`.

**15 December · Simplify the inputs.** Removing 100 development licence images reduced the count to 112,801. Moving the remaining generated licence records to bundled examples reduced it to 112,701. An intermediate design separated TLC, Bitext and synthetic exports and used structured policy clauses without PDFs. The subsequent consolidation brought generation and import back into one workflow.

## Current operations export

**15 December · Return to the target size.** The five-month design exceeded the 95,000–105,000 input range. The replacement kept stratification, chronological separation and linked evidence while using one January 2026 source month. It restored 20 policy PDFs and 200 synthetic licence JPEGs with masked PNG placeholders. Standalone samples remain separate.

**16–17 December · Verify the replacement.** The [operations dataset record](../../operations-dataset.md) covers earlier corrections and replay evidence. On 17 December a fresh build reproduced the existing manifest and 99,541 inputs. All ten dataset checks passed. The [current summary](summary.json) records this run. Its 8,000 holdout trips support evaluation on later January pickups. They cannot establish generalisation to October or another season.
