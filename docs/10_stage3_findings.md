# Stage 3 findings: observed results vs interpretation (preliminary; not the CFO memo)

All numbers come from `docs/07_business_questions.md` (reproduce with `python src/business_questions.py`). Margin is the approved primary definition (no refund adjustment). Nothing here is a causal claim.

## A. Observed results
| topic | observed |
|---|---|
| Volume | 316,981 delivered orders in 16 weeks; 173,726 since launch, of which 29,343 are night orders (16.89%) |
| Order value | night AOV ₹475.08 vs day ₹575.30 (night is 17.4% lower) |
| Margin per order | night **-₹21.52** (total -₹631,513) vs day **+₹97.17** (total +₹14.03M); overall +₹13.40M, ₹77.13 per order |
| Night cost build-up per order | net revenue ₹113.71 - rider ₹58.00 - packaging ₹7.00 = **+₹48.71 before the store cost**, then - store cost ₹70.23 = -₹21.52 (day: revenue ₹138.99, rider ₹34.81, packaging ₹7) |
| Fixed night store cost | ₹2,060,800 = 61.8% of night net revenue; the same ₹515,200 for each city |
| Cities, margin per night order | Bengaluru -₹1.77; Mumbai -₹9.41; Gurugram -₹50.65; Hyderabad -₹52.14 (most negative) |
| Cities, night orders per store-night | Bengaluru 44.96; Mumbai 40.06; Gurugram 23.39; Hyderabad 22.59 |
| Cities, margin before store cost | ₹47.68 to ₹49.65 per night order in all four cities |
| Refund rate (original-order basis) | night 2.72% vs day 1.81%. By refund-row timestamp the rates would be 3.71% vs 1.66% (not the definition) |
| Refund scenarios, night margin per order | A -₹21.52; B -₹24.36; C -₹34.44. Day: A +₹97.17; B +₹94.88; C +₹86.76 |
| On time | night 80.31% vs day 66.58%, but night promises 15 minutes and day 10. Strictly-faster reading: 71.66% vs 55.63% |
| Night repeat | 85.72% (7,687 of 8,968 night customers had 2+ night orders); 97.97% had 2+ orders of any kind |
| Experiment (descriptive) | night orders per assigned user 0.7467 (free delivery, n=21,098) vs 0.6501 (control, n=20,902): lift +14.85% |
| Experiment decomposition | share of assigned customers with a night order 21.53% vs 21.18%; night orders per night buyer 3.47 vs 3.07 |

## B. Interpretation (preliminary)
1. **Under the approved definition, night delivery loses money in aggregate**, and the sign does not change under refund scenarios B or C.
2. **The loss comes from fixed store cost spread over too few orders, not from negative unit economics.** Each night order earns about ₹48.71 before the store cost (less than a day order, because the rider costs ₹58 against ₹34.81), but ₹70.23 of store cost lands on it. At the same per-order economics, break-even would need about 42,300 night orders, +44% on the 29,343 observed (illustrative arithmetic, not a forecast).
3. **Volume per store-night separates the cities.** Unit economics are similar everywhere (₹47.7 to ₹49.7 before store cost), but each city pays the same ₹515,200. Bengaluru needs about +3.6% more night orders to break even, Mumbai about +20%, Gurugram and Hyderabad more than double (+106% and +105%). The city ranking is identical in all three refund scenarios.
4. **Refunds make the picture slightly worse at night** (night refund rate is higher than day) but do not change the conclusion; the size of the effect depends on which refund treatment is believed (₹2.84 or ₹12.92 per night order).
5. **On-time rates cannot be compared head-to-head** because the promises differ; night orders meeting a 15-minute promise is not evidence of faster night delivery.
6. **Night customers come back:** most night customers order at night repeatedly, which is the Growth team's habit argument. Repeat is measured among people who already ordered at night, so it cannot say whether night attracts new habits.
7. **Free-delivery lift (+14.85%):** free-delivery customers placed more night orders per assigned customer. In this data the difference comes mostly from more orders per night buyer (3.47 vs 3.07) rather than more buyers (21.53% vs 21.18%). This is a rate comparison only: no confidence interval, no significance test, no adjustment for the baseline imbalance found in Stage 1, and the free group also forgoes the night delivery fee (₹25 for control vs ₹0 in the Stage 1 data). Stage 4 must test whether the extra orders offset the waived fees and whether the effect fades over the weeks.

## C. What this does not show
- It does not show that night delivery would be profitable at higher volume, or that free delivery caused extra orders.
- Cancelled orders and their costs are outside the margin (delivered orders only).
- Margin treats all store cost as night cost, as the cost sheet states.
