# Stage 4 business recommendation (preliminary input to the CFO memo; not the memo)

Evidence labels: **observed** = measured; **estimate** = statistical estimate with a 95% CI from customer-level analysis; **projection** = arithmetic on a stated assumption. Sources: `docs/11_unit_economics.md`, `docs/12_experiment_analysis.md`, `outputs/stage4/`.

## 1. Free night delivery (night fee Rs0 vs Rs25): discontinue the full waiver
**What the experiment shows**
- It raised night orders: 0.7467 vs 0.6501 per assigned customer, +14.85% (95% CI 10.1% to 19.8%; p = 1.7e-10; permutation p = 5e-05). Adjusting for the baseline imbalance changes the difference by +0.4%, so the imbalance does not drive it. *(estimate)*
- It did not clearly bring more customers to night delivery: the share with any night order is 21.53% vs 21.18% (+1.7%, CI -2.0% to +5.5%, p = 0.38). Most of the lift is more orders per night buyer (3.47 vs 3.07, descriptive because buyers self-select). *(estimate)*
- **The lift fades.** +36.6% in week 1, about 0% in week 8; +22.4% in weeks 1-4 vs +7.5% in weeks 5-8. The change between halves is -0.048 orders per customer (CI -0.064 to -0.032); the cluster-robust slope is -0.0034 per week (p = 5e-14). The control group's weekly rate is flat (+0.0005 per week, p = 0.12). So the decline in pooled weekly night volume seen in Stage 3 came from the free group fading, not from falling demand. *(estimate)*
- **The waiver cost more than the extra orders earned.** Fees not collected: Rs393,850 (15,754 free-group night orders x Rs25; the Rs25 vs Rs0 split is observed on every night order). Extra orders were worth about +Rs126,300 and other mix +Rs4,300, so night variable margin fell by **Rs263,248** over 8 weeks (CI -Rs298,652 to -Rs227,844). Every week was negative and it worsened to -Rs45,779 in week 8, when the extra orders were about zero but the waiver still cost Rs44,425. The lift needed to break even is +66.4% against +14.9% observed. Refund scenarios B and C give -Rs268,664 and -Rs287,868. *(estimate)*
- No offset elsewhere: day orders +0.033 per customer (CI -0.026 to +0.091, not significant); night plus day variable margin per customer -Rs7.47 (CI -13.77 to -1.16; Holm-adjusted p = 0.061, so weaker evidence than the night-only result). *(estimate)*
- Guardrails: night AOV, on-time % and refund rate show no group difference. Night cancellations per customer are 24% higher in the free group (0.0330 vs 0.0266, Holm p = 0.001); the cause is unknown. *(estimate)*
- Exploratory: the order lift is positive in all four cities and the margin effect is negative in all four (heterogeneity p = 0.32). Customers with no pre-launch order show a larger lift (+30% vs +13%, heterogeneity p = 0.027), yet their margin effect is still negative (-Rs8.19 per customer).

**Decision:** return the night fee to Rs25 for everyone. If Growth wants an incentive, size it from the break-even bound: with the observed overall lift the largest waiver that volume could repay is about Rs8 per order, and about Rs4 at the weeks 5-8 lift *(projection: assumes the same lift at a smaller waiver; a smaller waiver would probably give a smaller lift, so these are upper bounds)*. Prefer time-boxed or first-order-only offers.

**Confidence.** High that the full waiver reduced night variable margin during these 8 weeks. Moderate on how the effect continues beyond 8 weeks. This experiment cannot say whether the offer created lasting habits, because no customer lost the offer during the window.

## 2. Night operations by city (under the Rs25 fee that every control customer paid)
Projection: each randomised arm applied to all customers in a city; CIs reflect sampling uncertainty only. *(projection)*

| city | night orders per store-night | break-even per store-night | 8-week night margin | 95% CI | volume change needed |
|---|---:|---:|---:|---|---:|
| Bengaluru | 42.6 | 37.2 | +Rs75,430 | +42,433 to +108,427 | -12.8% (has headroom) |
| Mumbai | 36.7 | 37.1 | -Rs6,086 | -36,899 to +24,728 | +1.2% |
| Hyderabad | 21.5 | 36.4 | -Rs210,871 | -234,934 to -186,808 | +69.3% |
| Gurugram | 21.1 | 37.7 | -Rs226,502 | -249,830 to -203,174 | +78.5% |
| All cities | 30.5 | 37.1 | -Rs368,266 | -424,489 to -312,042 | +21.8% |

- **Bengaluru: continue and optimise.** Mumbai: continue and monitor weekly (about break-even).
- **Gurugram and Hyderabad: restrict or pause pending a pilot.** Observed: 0 of 224 and 1 of 224 store-nights cover their own Rs2,300, and every one of the 8 stores loses money. Closing both would remove about Rs437k of loss over 8 weeks under Rs25 terms (projection, assumes the Rs2,300 is fully avoidable and lost night orders mostly vanish); Bengaluru plus Mumbai alone would have earned about +Rs69k. Substitution of night orders into day orders would improve this further but is not estimated.
- Observed: store-nights with 50+ orders were profitable 73% of the time, 40-49 orders 37%, below 30 never. Concentrating volume is the lever; whether fewer stores would concentrate orders is untested.

## 3. Conditions for profitability (arithmetic, each lever alone, no demand response; projection)
Under Rs25 terms a night order earns Rs61.99 before the fixed cost. The all-city loss of Rs368,266 over 8 weeks closes with any one of: +21.8% night volume (37.1 orders per store-night vs 30.5); Rs13.49 more net revenue per night order; a 17.9% cut in the Rs2,300 store-night cost; or rider cost per night order cut from Rs58 to about Rs44.5.

## 4. Practical next steps (in priority order)
1. Switch the waiver off, but randomly keep it for a share of former free-group customers for 2 more weeks, to measure whether orders persist after the offer (tests the habit claim directly).
2. If an incentive is wanted, test small or time-boxed offers (Rs5 off, first night orders only) against Rs25, sized by the break-even bound.
3. Pilot fewer night stores in Gurugram and Hyderabad (2 of 4 each), randomised by city-week where possible, and measure orders per store-night and on-time/cancellations.
4. Test a night minimum order value or bundles: night AOV is Rs475 vs Rs575 by day.
5. Review night rider cost (Rs58 vs Rs34.81 by day is Rs23.19 of the Rs118.70 per-order margin gap).
6. Investigate the higher night cancellation rate in the free group.
7. KPI: weekly night orders per store-night by city against about 37.

## 5. What this analysis cannot tell you
One 8-week experiment, one contrast (Rs0 vs Rs25), four cities; behaviour after the offer ends; effects on new customers (every customer existed before launch); capacity or interference effects between groups; whether the store-night cost is partly avoidable; the cost of cancelled orders. Subgroup and city results are exploratory.
