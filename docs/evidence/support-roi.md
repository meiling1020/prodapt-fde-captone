# Ride-hailing support copilot: estimated savings and return on investment

17 December 2026

The [editable budget workbook](support-budget.xlsx) projects **₹6.01 million in first-year net savings and a 21.1% return on investment (ROI)** with a four-month rollout. The original immediate-adoption estimate below remains a comparison point. Both assume 30% of saved time reduces overtime or hourly contractor payments. Actual savings and ROI remain unverified.

## Budget with a phased rollout

The [Week 6 cost and ROI worksheet](../../../Week%206/Day25%20-%20Cost%20Estimation,%20Langgraph/Day21_Cost_and_ROI_Worksheet.xlsx) provides the method for estimating build costs, recurring costs, cash benefits, payback and the buy alternative. The [Week 5 feature cost exercise](../../../Week%205/Day22%20-%20SLMS%20and%20Token%20Cost/Day%2022%20Hands-on%20Assignment/Exercise_3_feature_cost_calculator.py) supplies example token rates. The workbook uses illustrative prices and usage assumptions. The local rules-only load test provides no evidence of billed model usage.

Open **Drivers** and replace the blue estimates with pilot data and supplier quotes. Enter zero explicitly where appropriate. Keep all inputs populated. **Monthly** shows the upfront investment in month zero and the next 36 monthly cash flows. **Decision** compares returns, break-even volume and build versus buy costs.

| Planning measure | Immediate adoption | Phased rollout |
| --- | ---: | ---: |
| Share assisted in months 1–4 | 60% throughout | 15%, 30%, 45%, 60% |
| First-year hours released | 438,000 | 383,250 |
| First-year cash savings before costs | ₹39,420,000 | ₹34,492,500 |
| Upfront cost | ₹6,000,000 | ₹6,000,000 |
| First-year operating cost | ₹24,000,000 | ₹22,486,836 |
| First-year net savings | ₹9,420,000 | ₹6,005,664 |
| First-year ROI | 31.4% | 21.1% |
| First month-end with costs recovered | 5 | 8 |

The phased plan budgets 300 engineering days at ₹15,000 plus ₹500,000 for launch and training, with 20% contingency. Monthly fixed costs total ₹1.4 million. At full adoption, 1,095,000 assisted contacts at one call each cost an estimated ₹541,603 per month including a 15% token reserve. This leaves about ₹58,397 below the original ₹2 million monthly allowance.

**Recommendation.** Pilot before committing to a build. Under these assumptions, at least 24.78% of released hours must reduce paid costs to break even in year one. At 20%, the first-year loss is ₹5.49 million. Verify paid hours avoided, billed tokens and calls per contact first. The 36-month build cost of ₹75.09 million is ₹13.31 million below the illustrative vendor total of ₹88.40 million. Obtain comparable quotes covering safety controls, service levels and data protection before choosing a supplier.

## Original immediate-adoption scenario

### Before and after adoption

[PRD §9](../PRD.md#9-non-functional-requirements) assumes 60,000 support contacts per day. Over 365 days, that amounts to 21.9 million contacts. Handling times, adoption, hourly rates and costs below are illustrative assumptions. All amounts are in Indian rupees (₹).

The model assumes agents use the copilot for 60% of contacts and save two minutes per assisted contact across evidence review, policy lookup and response drafting. Handling time includes verification, approvals and follow-up work. The other 40% of contacts take the same time as before. All mandatory safety procedures and refund approvals remain in place.

| Metric | Before | After | Change |
| --- | ---: | ---: | ---: |
| Average handling time for contacts selected for assistance | 10 min | 8 min | 20% less |
| Average handling time across all contacts | 10 min | 8 min 48 sec | 12% less |
| Daily staff hours | 10,000 | 8,800 | 1,200 fewer |
| Annual staff hours | 3,650,000 | 3,212,000 | 438,000 fewer |
| Annual staff and contractor spending | ₹1,095,000,000 | ₹1,055,580,000 | ₹39,420,000 less |
| Additional annual operating costs | ₹0 | ₹24,000,000 | ₹24,000,000 more |
| One-time implementation costs | ₹0 | ₹6,000,000 | ₹6,000,000 more |
| **Total first-year spending in scope** | **₹1,095,000,000** | **₹1,085,580,000** | **₹9,420,000 less** |

### How the estimates work

1. **Time saved.** 60,000 contacts × 365 days × 60% assisted × 2 minutes ÷ 60 = 438,000 hours per year.
2. **Cash savings.** At ₹300 per hour, the time saved is worth ₹131.4 million annually. If 30% reduces paid overtime or contractor hours, spending falls by ₹39.42 million. Staff can use the remaining 70% of the time for other work.
3. **Copilot costs.** Model usage, infrastructure, monitoring and maintenance cost an assumed ₹2 million per month. Development, integration and training add ₹6 million upfront. Both scenarios exclude unchanged overhead.
4. **First-year return.** Annual cash savings of ₹39.42 million minus ₹24 million in operating costs and ₹6 million upfront leave ₹9.42 million. Dividing this by the ₹30 million first-year investment gives **31.4% ROI**.
5. **Payback.** Annual net savings from year two onward are ₹15.42 million. If full savings begin in month one, the upfront investment pays back in about **4.7 months** (₹6 million ÷ ₹1.285 million per month).

### How much saved time must reduce spending?

| Share of saved hours that reduces spending | First-year net savings | First-year ROI |
| ---: | ---: | ---: |
| 0% | −₹30,000,000 | −100% |
| 20% | −₹3,720,000 | −12.4% |
| 30% | ₹9,420,000 | 31.4% |
| 50% | ₹35,700,000 | 119% |

The first-year break-even point is **22.83%** (₹30 million ÷ ₹131.4 million). If payroll and contractor bills stay fixed, the team gains capacity while cash spending rises by the cost of the copilot.

## How to validate the estimates

1. Compare assisted and unassisted groups over the same period. Match city, contact type, complexity and agent experience. Divide total staff time by contact count and track repeat contacts and rework.
2. Use payroll and contractor invoices to identify variable costs that actually fell. Use model and infrastructure bills, maintenance hours and implementation expenses to calculate incremental costs. Count each saving or expense once.
3. Track incorrect refunds, repeat contacts, missed critical safety cases and escalation delays. The [mixed load test](tasks/RHC-034-load-and-scalability-testing/locust-production-scale.md) measured 8.59 seconds at the 95th percentile for chat response time. Agent handling time requires a separate measurement.
4. Confirm what “SEO” means and how to measure it. The assignment leaves it undefined, so this estimate excludes it. There is no evidence of a direct effect on search engine optimization. If the intended metric is escalation rate, compare the share of routine cases transferred to senior staff. Exclude mandatory safety escalations from any reduction target.
