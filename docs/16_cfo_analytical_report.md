# Zippto Night Owl: CFO report

**Are late-night orders making or losing money?** AccioJob India AI Open Challenge, Round 2 (Data Analyst, Build). 26 December 2026.

Evidence labels used throughout: **[Observed]** measured in the data. **[Estimate]** a statistical estimate with a confidence interval. **[Projection]** arithmetic on a stated assumption, not a forecast. **[Proposed]** a recommendation.

---

# Part A: Executive memo


**To:** Chief Financial Officer, Zippto

**From:** Analytics team (AccioJob India AI Open Challenge, Round 2)

**Date:** 26 December 2026

**Subject:** Midnight to 4 AM delivery: what the data says and what we should do

**1. Recommendation: CHANGE the programme. Do not continue it as run, and do not expand it.** End the blanket free night delivery now. Keep night delivery in Bengaluru and Mumbai. Restrict or pause it in Gurugram and Hyderabad until a pilot shows it can reach break-even. No expansion is supported by the evidence.

**2. Where Night Owl stands [Observed, 28 Sep to 22 Nov, 29,343 night orders].** A night order earns ₹48.71 after rider and packaging, but fixed store cost adds ₹70.23 per night order, so the average night order ends at **−₹21.52** (a loss), **−₹6,31,513** in total over eight weeks, while a day order earns **+₹97.17**. Fixed store cost is ₹20,60,800, or 61.8% of night net revenue, and only 141 of 896 store-nights (15.7%) cover their own ₹2,300. This is mainly a volume problem: unit economics are positive, volume per store is too low.

**3. Free delivery [Estimate: randomised test, 42,000 customers, all included].** Night orders per customer rose **+14.85%** (95% CI 10.1% to 19.8%), but the lift faded from +22.4% in weeks 1 to 4 to +7.5% in weeks 5 to 8 and about zero in week 8. We gave up ₹3,93,850 of fees; the extra orders earned about ₹1,26,300. Net effect on night margin: **−₹2,63,248** (95% CI −₹2,98,652 to −₹2,27,844). To repay the waiver, extra orders would have needed to be 66.4% above the control rate. More orders did not mean more profit.

**4. Cities [Projection: if every customer paid the ₹25 night fee; 8 weeks].**

| City | Orders per store-night | Needed to break even | Night margin | Proposed action |
|---|---|---|---|---|
| Bengaluru | 42.6 | 37.2 | ₹75,430 | Continue and optimise |
| Mumbai | 36.7 | 37.1 | −₹6,086 | Continue and monitor |
| Hyderabad | 21.5 | 36.3 | −₹2,10,871 | Restrict or pause pending a pilot |
| Gurugram | 21.1 | 37.7 | −₹2,26,502 | Restrict or pause pending a pilot |

**5. How sure are we, and what do we not know [Estimate / Limits].** Assignment was random and the money result is solid for these eight weeks and this ₹0 versus ₹25 comparison; a small baseline imbalance changes the result by +0.4% only. We do not know whether free delivery builds lasting habits (nobody lost the offer), what other fee levels would do, or how much of the ₹2,300 store cost is avoidable. City figures are projections with sampling uncertainty only; subgroup results are exploratory. Night cancellations were higher with free delivery (0.0330 vs 0.0266 per customer, cause unknown).

**6. Actions [Proposed].** *30 days:* end the ₹0 night fee (keeping it for a random share of former free customers for two weeks to test habits); track weekly night orders per store-night by city against about 37.1; investigate cancellations. *60 days:* pilot fewer night stores in Gurugram and Hyderabad; test small, time-boxed incentives against ₹25 (the largest waiver the observed lift could repay is about ₹8.02 per order, about ₹4.30 at the later-weeks lift). *90 days:* decide scale-back or closure city by city; review night rider cost (₹58 versus ₹34.81 by day) and store-night cost terms; test a night minimum order value.

**7. Decision requested.** Approve (a) ending the blanket ₹0 night fee, (b) the Gurugram and Hyderabad pilot with a 90-day review, (c) continued night service in Bengaluru and Mumbai with weekly monitoring, and (d) the two follow-up experiments.


---

# Part B: Detailed analysis

## 1. Business problem and objectives
Zippto, a 10-minute grocery app, launched midnight to 4 AM delivery on 28 September 2026 in four cities (16 night-enabled stores, four per city). Each night-enabled store costs ₹2,300 per night to staff and run. A randomly chosen half of customers also received free night delivery. The CFO's view is that nights burn cash; the Growth team's view is that nights build a habit. Objectives: (1) is a night order margin-positive; (2) should free delivery continue; (3) what should happen in each city; (4) what would make night delivery profitable. Night means orders placed 00:00 to 03:59 IST; since launch means 28 September 2026, 00:00 IST onwards (weeks 9 to 16).

## 2. Data and cleaning methodology
Sixteen weeks of orders (3 August to 22 November 2026), plus customers, stores, riders, an experiment assignment file and a cost sheet. Cleaning is a reproducible pipeline (`src/clean.py`); raw files are never modified and are fingerprinted before and after each run.

| Step | Rows |
|---|---|
| Raw order rows | 340,249 |
| Duplicate rows removed (1,133 exact copies + 2,569 re-stamped copies) | −3,702 |
| Unique order ids | 336,547 |
| Test orders removed (917 raw test rows; 17 already removed as duplicates) | −900 |
| Real rows | 335,647 |
| of which refund records (separate table) | 10,005 |
| of which cancelled orders (excluded) | 8,661 |
| **of which delivered orders (analysis set)** | **316,981** |

**Key data-quality decisions**

| Issue | What we found [Observed] | Decision | Why it matters |
|---|---|---|---|
| Duplicate orders | 3,702 extra rows; all agree on every business field once timestamps are normalised | Keep one row per order id (app row preferred); log every removal | Prevents about 1.1% double counting in orders and GMV |
| Mixed UTC and IST | 102,224 raw rows are stamped UTC (all legacy POS); in the 1,547 orders recorded by both systems the app clock is exactly 5h30m ahead | Convert UTC rows to IST (+5:30); treat unmarked timestamps as IST | Without it 16,346 rows would flip between night and day, 188 would cross the launch date and thousands of impossible pre-launch night orders would appear |
| City spellings | 13 spellings for 4 cities (102,359 rows non-standard) | Explicit mapping, no fuzzy matching; checked against the store's city | City answers would otherwise be split |
| Test orders | 917 raw rows from a QA customer | Exclude | Would inflate order counts and distort discounts |
| Refunds | 10,005 unique refund records (66 full, 9,939 partial; refunded GMV ₹33,74,553); stamped exactly 6 hours after the order | Keep separate from orders; link to the original order; classify night/day and launch period by the original order | Refund timestamps would move thousands of refunds across the night/day line |
| Fixed store cost | 896 eligible store-nights (16 stores x 56 nights); none had zero orders | Charge ₹2,300 per store-night to night orders only, split over that store-night's orders; the full grid is always counted | Keeps the fixed cost from disappearing on quiet nights |

## 3. Answers to the 12 business questions [Observed]
| # | Question | Answer | Notes |
|---|---|---|---|
| 1 | Delivered orders after cleaning, all 16 weeks | **316,981** orders | Excludes duplicates, test orders, cancelled orders and refund rows. |
| 2 | Net GMV by city since launch, ranked | 1. Bengaluru ₹3,21,23,772; 2. Mumbai ₹2,91,64,027; 3. Gurugram ₹1,70,17,373; 4. Hyderabad ₹1,68,15,853 | Net GMV = delivered GMV minus refunds linked to the original orders. |
| 3 | Night share of orders since launch | **16.89%** (29,343 of 173,726) | Night = 00:00 to 03:59 IST. |
| 4 | Average order value (GMV), night vs day | Night **₹475.08**; day **₹575.30** | GMV is before discounts and refunds. |
| 5 | On-time %, night vs day | Night **80.31%**; day **66.58%** | On time = delivered minutes ≤ promised; no missing delivery times. Night promises 15 minutes and day 10, so the rates are not comparable head to head. Strictly-faster reading: night 71.66%, day 55.62%. |
| 6 | Contribution margin per order, night vs day | Night **−₹21.52**; day **₹97.17** | Totals −₹6,31,513 and ₹1,40,30,314. Includes all 896 store-nights. No refund adjustment (primary). |
| 7 | City with the most negative night margin per order | **Hyderabad** (−₹52.14). Then Gurugram −₹50.65, Mumbai −₹9.41, Bengaluru −₹1.77 | Ranking identical under all three refund scenarios. |
| 8 | Night repeat rate | **85.72%** (7,687 of 8,968 night customers) | Two or more night orders. Sensitivity: two or more orders of any kind among night customers 97.97%. |
| 9 | Refund rate (refunded GMV / GMV), night vs day | Night **2.72%**; day **1.81%** | Classified by the original order. By the refund row's own timestamp it would read night 3.71%, day 1.66% (not used). |
| 10 | Duplicate order rows removed | **3,702** excess rows | 1,133 exact copies and 2,569 re-stamped copies; includes 123 refund rows and 17 test rows (3,685 without the test rows). |
| 11 | Raw rows with UTC timestamps | **102,224** raw rows | All from the legacy POS system; counted on raw rows including duplicates. |
| 12 | Night orders per assigned user, free vs control, and lift | Free delivery **0.7467** vs control **0.6501**; lift **+14.85%** | All 42,000 assigned customers in the denominator. Descriptive here; the statistical analysis is in section 8. |

Every answer is produced by a SQL query (`queries/q01` to `q12`) and checked against an independent calculation from the raw files.

## 4. Unit economics and margin formula
Net revenue = 22% × (GMV − discount) + delivery fee. Variable margin = net revenue − rider cost (by order hour) − ₹7 packaging. Contribution margin = variable margin − the order's share of the fixed store-night cost (night orders only).

| Per delivered order [Observed] | Night | Day |
|---|---|---|
| Net revenue | ₹113.71 | ₹138.99 |
| Rider cost | ₹58.00 | ₹34.81 |
| Packaging | ₹7.00 | ₹7.00 |
| **Variable margin** | **₹48.71** | **₹97.17** |
| Fixed store cost | ₹70.23 | ₹0.00 |
| **Contribution margin** | **−₹21.52** | **₹97.17** |
| Orders since launch | 29,343 | 144,383 |
| Total contribution margin | −₹6,31,513 | ₹1,40,30,314 |

Why night loses money: a night order brings in ₹25.28 less revenue than a day order (lower order value, ₹475.08 against ₹575.30), costs ₹23.19 more in rider cost, and carries ₹70.23 of store cost that day orders never carry. Before the fixed cost a night order still earns ₹48.71.

## 5. City profitability and the fixed-cost burden
| City [Observed] | Night orders | Orders per store-night | Variable margin per order | Fixed cost per order | Margin per order | Total margin | Store-nights covering ₹2,300 |
|---|---|---|---|---|---|---|---|
| Bengaluru | 10,070 | 45.0 | ₹49.39 | ₹51.16 | −₹1.77 | −₹17,816 | 98 of 224 |
| Gurugram | 5,239 | 23.4 | ₹47.68 | ₹98.34 | −₹50.65 | −₹2,65,380 | 0 of 224 |
| Hyderabad | 5,061 | 22.6 | ₹49.65 | ₹101.80 | −₹52.14 | −₹2,63,896 | 1 of 224 |
| Mumbai | 8,973 | 40.1 | ₹48.01 | ₹57.42 | −₹9.41 | −₹84,422 | 42 of 224 |

Variable margin per night order is similar everywhere (₹47.68 to ₹49.65). Each city carries the same ₹5,15,200 of fixed cost, so volume per store-night separates the cities: Bengaluru 45.0, Gurugram 23.4, Hyderabad 22.6, Mumbai 40.1 orders per store-night. The ₹2,060,800 fixed cost is 61.8% of night net revenue and 51.9% of all night costs. Store-nights with 50 or more orders were profitable 73.1% of the time; below 30 orders none were.

## 6. Break-even analysis: four different numbers
They answer different questions and use different denominators; they must not be mixed.

| Measure | Value | Denominator and meaning | Type |
|---|---|---|---|
| Night volume needed, today's mix of ₹0 and ₹25 fees | +44.2% (47.2 orders per store-night against 32.7 observed) | Variable margin ₹48.71 per order; denominator = the 29,343 night orders actually observed | [Projection] |
| Night volume needed if every customer paid the ₹25 night fee | +21.8% (37.1 against 30.5 orders per store-night) | Variable margin ₹61.99; denominator = the volume the control arm implies for all customers (27,305 night orders) | [Projection] |
| Extra orders free delivery needed to repay its own fee waiver | 66.4% | Relative to the control group's own night order rate; observed lift +14.85% overall and +7.5% in weeks 5 to 8 | [Estimate] versus arithmetic |
| Largest per-order waiver the observed lift could repay | ₹8.02 (overall lift); ₹4.30 (weeks 5 to 8 lift) | Control variable margin per night order × lift ÷ (1 + lift); assumes the same lift at a smaller waiver, so an upper bound | [Projection] |

By city (₹25 terms) the volume change needed is: Bengaluru −12.8%, Mumbai +1.2%, Hyderabad +69.3%, Gurugram +78.5%. A negative figure means the city already has headroom. Under refund scenarios B and C the all-city night volume needed becomes +53.1% and +96.2% (observed mix).

## 7. Refund sensitivity
Refunds are linked to the original order. The primary margin makes no refund adjustment, as approved. Scenarios are sensitivities, not alternative definitions: B subtracts 22% of refunded GMV (the margin lost on refunded goods); C subtracts 100% (the whole amount is lost).

| Margin per order [Observed inputs, scenario arithmetic] | A: primary | B: −22% of refunds | C: −100% of refunds |
|---|---|---|---|
| Night | −₹21.52 | −₹24.36 | −₹34.44 |
| Day | ₹97.17 | ₹94.88 | ₹86.76 |

Night stays negative and day stays positive in every scenario. The ranking of the four cities by night margin per order is unchanged across scenarios. The refund rate is higher at night (2.72% against 1.81%).

## 8. The free-delivery experiment
**Design.** On 28 September customers were randomly assigned: 21,098 to free delivery (night fee ₹0) and 20,902 to control (night fee ₹25; the day fee is ₹15 for everyone). The fee encoding was checked in the data: every control night order paid ₹25 and every free-delivery night order ₹0.

**Method.** *Intention-to-treat:* customers are compared as randomised, whether or not they used the offer, because that keeps the groups comparable. *All 42,000 assigned customers stay in the analysis*, including the 33,032 who never placed a night order, because the offer could change whether someone orders at all; dropping non-buyers would compare self-selected groups. Every test uses one number per customer (never single orders as independent observations): Welch t-test and confidence intervals, a permutation test (20,000 shuffles), a customer bootstrap (5,000 resamples), and Holm adjustment for secondary outcomes. The pre-specified primary outcome is night orders per assigned customer.

**Randomisation check.** The split is consistent with 50/50 (p = 0.339). The share of customers with a pre-launch order differs by 1.05 percentage points (Holm-adjusted p = 0.010), so the groups are not perfectly balanced. Re-estimating with a regression that adjusts for pre-launch behaviour (any order, order count, recent orders, pre-launch GMV, tenure, city) changes the primary effect by +0.4%: the imbalance does not drive the result.

| Outcome per assigned customer [Estimate] | Free | Control | Difference (95% CI) | Lift | p |
|---|---|---|---|---|---|
| Night orders per assigned customer (primary) | 0.7467 | 0.6501 | 0.0966 (0.0670 to 0.1262) | +14.9% | 1.7e-10 |
| Share of customers with >= 1 night order | 0.2153 | 0.2118 | 0.0035 (-0.0043 to 0.0114) | +1.7% | 0.377 |
| Day orders per assigned customer | 3.4539 | 3.4213 | 0.0326 (-0.0260 to 0.0912) | +1.0% | 0.275 |
| All orders per assigned customer | 4.2006 | 4.0714 | 0.1292 (0.0635 to 0.1949) | +3.2% | 1.2e-04 |

**Conversion or frequency?** The share of customers placing any night order barely moved (21.5% against 21.2%; lift +1.7%, not significant). Most of the lift is more orders from customers who order at night anyway (3.47 against 3.07 orders per night buyer; this comparison is conditional on ordering and is descriptive, not randomised).

**Weekly trend and fading.**

| Challenge week | Free rate | Control rate | Lift | 95% CI of lift |
|---|---|---|---|---|
| 9 | 0.1084 | 0.0794 | +36.6% | 27.0% to 46.9% |
| 10 | 0.1003 | 0.0789 | +27.2% | 18.2% to 36.8% |
| 11 | 0.0954 | 0.0851 | +12.0% | 4.1% to 20.6% |
| 12 | 0.0904 | 0.0790 | +14.4% | 6.2% to 23.2% |
| 13 | 0.0883 | 0.0801 | +10.2% | 2.2% to 18.8% |
| 14 | 0.0917 | 0.0815 | +12.5% | 4.5% to 21.1% |
| 15 | 0.0880 | 0.0819 | +7.5% | −0.4% to 15.9% |
| 16 | 0.0842 | 0.0843 | −0.0% | −7.2% to 7.7% |

The effect in weeks 1 to 4 was 0.0721 extra night orders per customer and in weeks 5 to 8 0.0244; the change is -0.0477 (95% CI -0.0637 to -0.0317), confirmed by a customer-level bootstrap and by a cluster-robust weekly regression slope of -0.0034 per week. The control group's own weekly rate is flat, so the decline in pooled night volume seen after launch came from the free group fading. This matters because the fee waiver keeps costing money while the benefit shrinks. Whether the cause is novelty, offer fatigue or earlier ordering (pull-forward) cannot be separated with these data.

**Financial impact (free-delivery group, 8 weeks, night variable margin before the fixed cost, which does not depend on the group).**

| Item | Amount | Type |
|---|---|---|
| Delivery fees not collected (15,754 night orders × ₹25) | ₹3,93,850 | [Observed] |
| Margin from extra orders (about 2,038 orders) | ₹1,26,300 | [Estimate] |
| Other differences in margin per order | ₹4,302 | [Estimate] |
| **Net effect on night variable margin** | **−₹2,63,248** (95% CI −₹2,98,652 to −₹2,27,844) | [Estimate] |
| Under refund scenario B / C | −₹2,68,664 / −₹2,87,868 | [Estimate] |

Weekly, the effect was negative in every week and worst in week 8 (−₹45,779), when the extra orders were close to zero but the waiver still cost ₹44,425. Night plus day variable margin per customer was −₹7.47 (95% CI −₹13.77 to −₹1.16); after multiple-comparison adjustment this wider measure is weaker evidence than the night-only result. Day orders did not fall, so night orders were not simply moved from the day.

**Whole-business scenarios [Projection].** Because every customer was in the experiment, each arm can be read as a policy for all customers.

| Policy applied to all customers | Night orders | Orders per store-night | 8-week night margin | 95% CI (sampling only) |
|---|---|---|---|---|
| All customers on control terms (night fee Rs25) | 27,305 | 30.5 | −₹3,68,266 | −₹4,24,489 to −₹3,12,042 |
| All customers on free night delivery (fee Rs0) | 31,362 | 35.0 | −₹8,92,316 | −₹9,34,813 to −₹8,49,818 |
| As observed (about half and half) | 29,343 | 32.7 | −₹6,31,513 | −₹6,66,796 to −₹5,96,230 |

**Guardrails among night orders.** Order value, on-time percentage and refund rate show no group difference (customer-clustered bootstrap). Night cancellations per customer were higher with free delivery (0.0330 against 0.0266; Holm-adjusted p = 0.001); the cause is unknown.

**Subgroups (exploratory).** The lift in orders is positive in all four cities and the margin effect negative in all four (city heterogeneity p = 0.32). Customers with no pre-launch order show a larger lift (+30.1% against +12.6%), yet their margin effect is still negative (−₹8.19 per customer). Many subgroups were examined, so these results are hypotheses, not findings.

## 9. Statistical integrity: what the experiment does and does not support
- **Causal reading.** Assignment was random, so the difference between groups can be read as the effect of the offer on orders and margin, for these customers, in these eight weeks, comparing ₹0 with ₹25 at night. It is one experiment; it does not establish effects of other fee levels, of longer horizons, or of lasting habits.
- **Significance is not profit.** The order lift is statistically strong (p about 1.7e-10) yet the offer lost money: more orders do not mean more profit when each extra order earns less than the fee given up on every order.
- **Fading.** A lift that shrinks while the cost continues makes the full-period average a poor guide to the future; weeks 5 to 8 are the better guide.
- **Baseline imbalance.** Small, adjusted for, and not material to the result.
- **Subgroups and cities.** Exploratory; confidence intervals are wide for small cells and no adjustment was made across all subgroups.
- **Projections.** City margins at the ₹25 fee assume the control arm's behaviour applies to every customer in the city; intervals reflect sampling uncertainty only.

## 10. Limitations and alternative explanations
- Eight weeks and a single contrast (₹0 against ₹25). Habit formation after the offer ends is untested.
- Possible explanations for the fading lift that were **not** tested: novelty wearing off, offer fatigue, orders pulled forward in time, supply or capacity limits (cancellations rose), or seasonality.
- Customers share stores and riders, so one group could affect the other's service; this was not measured.
- Costs of cancelled orders are not modelled. The cost sheet's ₹2,300 per store-night is treated as fully avoidable when a store stops night service; contract terms are unknown.
- Rider cost uses the supplied per-hour schedule, not measured costs.
- Break-even figures assume extra orders earn today's average variable margin and rider cost scales per order.

## 11. Recommendations
| Recommendation | Evidence | Confidence |
|---|---|---|
| **End the blanket ₹0 night fee** (return to ₹25) | [Estimate] net −₹2,63,248 over 8 weeks; lift fading to about zero; needed lift 66.4% versus +14.85% | High for the 8 weeks observed; moderate beyond |
| Keep night service in Bengaluru and Mumbai, monitored weekly | [Projection] ₹75,430 and −₹6,086 at the ₹25 fee; Mumbai's interval includes zero | Moderate |
| Restrict or pause Gurugram and Hyderabad pending a pilot | [Observed] 0 and 1 of 224 store-nights cover their cost; [Projection] about ₹4,37,373 lost over 8 weeks at ₹25 terms | Moderate; whether fewer stores would concentrate demand is untested |
| Pursue fixed-cost reductions | [Projection] a cut of about 30.6% in the ₹2,300 store-night cost would close the observed gap at today's volume, or ₹21.52 more net revenue per night order | Depends on contract terms we do not have |
| Test targeted incentives, not blanket waivers | [Projection] break-even waiver at most about ₹8.02 per order at the observed lift and about ₹4.30 at the later-weeks lift | Hypothesis to test |
| Monitor weekly: night orders per store-night by city against about 37.1, on-time %, cancellations, refund rate | [Observed] volume per store-night is the driver of profit | High |
| **Do not expand** night delivery | No evidence of profitability at current volume; the only profitable city is already served | High |

## 12. Reproducibility, validation and AI judgment
**Reproduce.** `pip install -r requirements.txt`, then `python src/clean.py`, `python src/validate.py`, `python src/business_questions.py`, `python src/unit_economics.py`, `python src/experiment_analysis.py`, `python src/validate_stage4.py`, `python src/build_dashboard_data.py`, `python src/build_report.py`, `python src/validate_report.py`. The dashboard runs with `streamlit run dashboard/app.py`. Random seed 20260928.

**Validation.** Independent checks written separately from the analysis code: Stage 2 cleaning 63 of 63, Stage 3 answers 31 of 31, Stage 4 44 of 44, dashboard 66 of 66 (plus the report checks). Each validator is itself tested by deliberately corrupting data or code and confirming it fails.

**Where AI helped, how it was checked, where it was wrong [M7].** Claude (an AI assistant) wrote the code, queries, tests and drafts of this report under the participant's direction; the participant reviewed and approved each stage on the reported validation results. Outputs were checked by independent recomputation (raw files, SQL and separate statistics code), reconciliation identities and the deliberate-corruption tests above. Genuine AI mistakes caught during the work include: an exact-copy duplicate count that looked at an already-overwritten city column (found by comparing with the Stage 1 numbers); a validation check that could never fail (found on re-reading and replaced); a SQL alias that grouped by an existing column of the same name (stopped by the database); fee-test corruptions that were internally inconsistent (found when a different check caught them); and a wrong column name in a data list (caught by the dashboard's own integrity check). The full log with dates and fixes is in `AI_USAGE_LOG.md`.
