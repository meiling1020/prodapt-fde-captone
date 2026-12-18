# Why TKT-101 recommends ₹100

The rider remembers a ₹380 estimate. The settlement shows ₹640. Using the estimate as the refund baseline would suggest ₹260 and ignore the verified tariff.

1. Check the assigned ticket and linked trip T-101. The trace covers 97 of 101 scheduled observations. The measured 13 km exceeds the planned 10 km by 30%. See the [GPS checks](../RHC-039-gps-jump-patterns/EXPLANATION.md).
2. Apply DEMO-FARE-v1 §2. Rounding to the nearest 300 m gives 43 units billed and 33 justified. At ₹38 plus ₹14 per unit, those fares are ₹640 and ₹500.
3. Deduct the ₹40 correction from the ₹140 excess. The remaining ₹100 fits within the ₹600 balance. Send it for [independent approval](../RHC-020-refund-and-suspension-approvals/EXPLANATION.md).

A fully corrected excess returns `no_refund`. Missing or unreliable route, settlement or policy evidence returns `needs_review` without an amount. [Incident payment analysis](../../../reference/INCIDENTS.md) counts affected riders and outstanding exposure. It cannot issue a credit. See the [fare fixture](../../../reference/FARE_AND_GPS.md).
