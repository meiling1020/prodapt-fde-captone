# From a fare ticket to one rider reply

Suppose the assigned reviewer opens TKT-101 and selects **Generate reply**. RideDesk checks the applicable document and its top clause against the source. These illustrative alternatives show how the same ticket can produce different drafts at the default 0.70 threshold.

| Search outcome | Reviewer sees |
| --- | --- |
| Verified clause with cosine similarity 0.82 | An editable draft using the clause, with a citation |
| Verified clause with keyword coverage 0.55 during keyword-only search | An editable draft based solely on ticket facts, without a citation |
| Missing or unverifiable guidance | Manual writing, even if a candidate ranked first |

BM25 ranks keyword matches. Hybrid search combines keyword and vector ranks using reciprocal rank fusion (RRF). RRF chooses the order. The threshold uses full-precision cosine similarity in hybrid mode or keyword coverage in keyword-only mode. The two scales measure different things. See [policy search](../../../reference/POLICY_SEARCH.md).

Both draft examples assume generation succeeds. Write manually if no usable draft returns. If the ticket or policy changes during generation, refresh and start again. Review the wording and send the [single outcome reply](../../../reference/RIDER_REPORTS_AND_SAFETY.md#send-an-outcome-reply) separately. A recommendation alone cannot establish that a refund was paid.
