# WALKTHROUGH NOTES (Stage 1)

## Five most important findings, in plain language
1. **Same order, twice.** 3,702 orders were recorded two times, often by two different systems, sometimes spelling the city differently. If you only drop exact copies you keep 2,569 of them. So the key is `order_id`.
2. **Two clocks.** The legacy POS writes UTC (ends in `Z`), the app writes IST. IST is 5h30m ahead. If you ignore that, 16,346 orders land in the wrong night/day bucket, 188 cross the launch date, and you "find" 3,568 night orders before night delivery existed.
3. **Refunds are separate negative rows** named `<order>-R`, always exactly 6 hours after the order. They link to the original by id (10,128 of 10,128), are mostly partial (median 60% of the order), and have 123 duplicates. They are not new orders. Classify by the original order.
4. **Test orders.** 917 QA rows (customer `C_TEST_QA`), 886 of them "delivered". They would inflate every count.
5. **The denominator is the customer, not the order.** 42,000 customers were assigned; 33,032 placed no night order since launch. Dropping them would make the lift look far bigger than it is.

## Five likely evaluator questions
**1. Why dedup on order_id, and which row did you keep?**
I checked all 3,702 duplicate groups: none differ in customer, store, rider, status, amounts or (after converting to IST) time. They differ only in raw timestamp format, source system or city spelling. So any row carries the same information; I keep the app row for determinism and log every removed row.

**2. How do you know the Z timestamps are UTC and how do you convert?**
In all 1,547 orders present in both systems the app clock is exactly 5h30m after the legacy clock. The Z suffix means UTC, so UTC+5:30 gives IST. Independent check: after conversion legacy orders occupy 06:00-23:59 like app orders, there are no pre-launch night orders, and no night orders at night-disabled stores. Treating Z as IST breaks all three.

**3. How do refunds affect your numbers?**
They never count as orders. Net GMV = delivered GMV minus refund amounts matched by order id, and each refund is assigned to the original order's date and night/day band. Refund rate = refunded GMV / GMV in the same band.

**4. Could the experiment result be wrong?**
Yes. The split is statistically consistent with 50/50 (p=0.34) and balanced by city, but share of customers with a pre-launch order differs slightly (86.8% vs 85.8%, p=0.0017), so I report an adjusted analysis too. Other risks: novelty effect over the 8 weeks, multiple comparisons, effects that are limited to nights, and the fact that this shows association with the fee waiver only under random assignment, so I only claim effects for this experiment, not for other fee levels.

**5. How did you compute margin and the store-night cost?**
Net revenue = 22% x (GMV - discount) + fee, minus rider cost by IST order hour, minus Rs7 packaging, minus store cost. Store cost = 16 night stores x 56 nights x Rs2,300 = Rs2,060,800, charged to night orders only, built from a full store x night grid so empty store-nights would be included (here none are empty). Refund treatment is a stated assumption with a sensitivity.

## Added after review

**6. Why not just use Rs70.23 for every night order?**
Because the cost sheet says the Rs2,300 is spread over that store-night's orders. An order on a store-night with 10 orders carries Rs230; with 66 orders, Rs34.85. The order-weighted average of those allocations is exactly total fixed cost / night orders = Rs70.23, so headline night and city margins do not change, but store-level, date-level and per-order views do. Everything reconciles to Rs2,060,800.

**7. How many nights and why?**
56 (28 Sep to 22 Nov): 16 weeks from Monday 3 Aug, launch at the start of week 9, so 8 weeks x 7 nights. 23 Nov holds only refund rows, caused by their 6-hour lag.

**8. The baseline gap is statistically significant. Is the experiment broken?**
Not necessarily. The split is consistent with 50/50 (p=0.34) and balanced by city. The share with any pre-launch order differs by 1.05 pp (p=0.0017, Holm 0.010). I cannot tell from data whether it is chance or assignment quirk, so I report unadjusted and covariate-adjusted results. Pre-launch behaviour barely predicts night orders (corr about 0.005), so the night-orders result should be insensitive to it; I verify rather than assume.


# Stage 3 notes: the 12 business questions

## Plain-language definitions (with this dataset's numbers)
- **GMV vs net GMV.** GMV is the value of the orders customers placed (before discounts). Net GMV subtracts money refunded on those orders. Since launch: GMV ₹97.0M, refunded ₹1.88M, net ₹95.1M, ranked Bengaluru > Mumbai > Gurugram > Hyderabad.
- **Contribution margin.** What one order leaves after the costs that depend on it. Zippto keeps 22% of the goods value after discount plus the delivery fee (net revenue), then pays the rider, packaging and, for night orders, a share of the store cost.
- **Fixed cost allocation.** Each night-enabled store costs ₹2,300 every night whether or not it sells anything: 16 stores x 56 nights x ₹2,300 = ₹2,060,800. We charge it to night orders only. Per order it is ₹2,300 divided by that store-night's orders; overall it averages ₹70.23.
- **Refund treatment.** Refunds are separate negative rows linked to their original order. The primary margin ignores them (approved); two labelled scenarios subtract 22% or 100% of refunded GMV. Refund rate = refunded GMV / GMV, classified by the original order's time.
- **Night repeat rate.** Among customers with at least one night order since launch, the share with at least two night orders: 7,687 of 8,968 = 85.72%.
- **Intention-to-treat denominator.** The experiment gave free delivery to customers, so the rate is night orders divided by ALL assigned customers in the group (21,098 and 20,902), including those who never ordered. Using only buyers answers a different question (3.47 vs 3.07 orders per buyer).
- **Percentage lift.** (free rate / control rate - 1) x 100 = (0.7467 / 0.6501 - 1) x 100 = +14.85%. It describes the gap; it does not say whether it could be chance.
- **Why independent validation matters.** If the SQL and the check share the same mistake, both agree and both are wrong. Our check recomputes every answer from the raw CSVs in separate code (city from the store table, own timestamp conversion, own dedup) and a mutation test proves it fails when data is broken.

## Five likely interviewer questions
**1. Night orders make money before store costs, so why is night margin negative?**
Each night order leaves ₹48.71 after rider and packaging, but the ₹2,060,800 fixed store cost is 61.8% of night net revenue and works out to ₹70.23 per night order. The loss is a volume problem: Bengaluru needs about 3.6% more night orders to break even, Gurugram and Hyderabad more than double.

**2. How did you handle refunds, and does it change the answer?**
Refund rows are not orders. I link each to its original order by id, count it in the original's night/day band and launch period (refund rows are stamped 6 hours later, so their own time would give night 3.71% instead of 2.72%). The primary margin ignores refunds as approved; subtracting 22% or 100% of refunded GMV moves night margin to -₹24.36 or -₹34.44 and does not change the sign or the city ranking.

**3. What does the +14.85% lift mean, and what does it not mean?**
Free-delivery customers placed 0.7467 night orders each against 0.6501 for control, counting every assigned customer. It is descriptive: no confidence interval, significance test or adjustment for the small baseline imbalance yet. The free group also loses the night delivery fee, so Stage 4 must check whether the extra orders pay for it, and whether the effect fades over the weeks.

**4. How do you know your SQL is right?**
Every answer is recomputed in pandas from the raw CSVs using separate code, plus reconciliation identities (night + day = total, city totals = overall, fixed cost = 896 x ₹2,300). I also corrupted copies of the data eight ways and confirmed the checks fail each time.

**5. Night on-time is 80% and day is 67%. Is night service faster?**
Not necessarily. Night orders promise 15 minutes and day orders 10, so they are measured against different promises. Even reading "within" as strictly faster, night is 71.66% and day 55.63% against different bars; I would compare actual delivery minutes before claiming night is faster.


# Stage 4 notes: unit economics and the experiment

## Formulas and ideas in plain language
- **Variable vs fixed.** Variable cost appears with each order (rider Rs58 at night, Rs7 packaging). Fixed cost is paid regardless (Rs2,300 per night-enabled store per night). Variable margin = net revenue - variable costs (night Rs48.71 per order). Contribution margin = variable margin - fixed cost share (night -Rs21.52).
- **Break-even.** Orders needed = fixed cost / variable margin per order. Per store-night: Rs2,300 / Rs48.71 = 47.2 orders (observed 32.7). It is a projection: it assumes extra orders earn today's average.
- **Intention-to-treat (ITT).** Compare groups as assigned, using all 42,000 customers, whether or not they used the offer. It keeps the randomisation intact.
- **Welch t-test and CI.** Compares two averages without assuming equal spread; the 95% CI is the range of differences consistent with the data. One value per customer.
- **Relative lift CI.** Lift = free / control - 1; its CI comes from the log of the ratio (delta method).
- **Permutation test.** Shuffle free/control labels 20,000 times; p = how often luck alone gives a gap at least as big. **Bootstrap:** resample whole customers 5,000 times to see how much the answer wobbles.
- **Adjusted model (OLS with HC3).** Same comparison after accounting for pre-launch behaviour because Stage 1 found a small imbalance; robust standard errors do not assume equal variances. Result: +0.4% change, so imbalance is not driving it.
- **Holm.** Stricter p-value bar when testing several secondary outcomes.
- **Fading test.** Effect in weeks 1-4 vs 5-8, and a regression slope of the effect by week with errors clustered by customer (a customer appears 8 times).
- **Financial decomposition (exact identity).** Effect on night variable margin = volume effect (extra orders x control margin per order) + fee waiver (-Rs25 x free night orders) + other mix. 126,300 - 393,850 + 4,302 = -263,248.
- **Whole-business scenario.** Because every customer was in the experiment, each arm can be read as a policy for everyone (projection).

## Code sections to understand
`stage4_lib.load_customers` (builds one row per assigned customer with zeros and asserts it agrees with Stage 2); `welch`, `ratio_ci`, `bootstrap`, `permutation_p`, `ols_hc3`; `experiment_analysis.py` section 5 (weekly and fading) and section 8 (financial decomposition with an assertion that the parts add up); `unit_economics.break_even` and the store-night table.

## Likely interviewer questions
**1. Why use all 42,000 customers and not only those who ordered?** The offer was randomised across customers. Dropping non-orderers would compare self-selected groups and could hide customers who were tempted or put off. 33,032 customers placed no night order and still count.
**2. The lift is significant (+14.85%, p = 1.7e-10), yet you recommend ending free delivery. Why?** Orders rose, money fell: Rs393,850 of fees waived against about Rs126,300 of margin from extra orders, net -Rs263,248 (CI -Rs298,652 to -Rs227,844). The lift would need to be 66% to break even, and it faded to about zero by week 8.
**3. How do you know the effect fades and it is not noise?** Weeks 1-4 +22.4% vs weeks 5-8 +7.5%; the change is -0.048 orders per customer (CI -0.064 to -0.032), confirmed three ways (Welch, bootstrap, cluster-robust slope), while the control group's own trend is flat.
**4. Why customers and not orders as the unit?** A customer's orders are correlated. Treating 29,343 orders as independent would make confidence intervals too narrow. Every test uses one number per customer, or resamples customers.
**5. The groups differed slightly at baseline. Does that matter?** 86.8% vs 85.8% had a pre-launch order (Holm p = 0.010). I re-estimated with HC3-adjusted regression on pre-launch behaviour; the effect moved by 0.4%. Pre-launch behaviour barely predicts night orders anyway.
**6. What can this experiment not tell you?** Whether the offer built lasting habits (nobody lost it), other fee levels, effects on new customers, capacity spillovers; everything beyond 8 weeks is projection.


# Stage 5 notes: the dashboard

## Architecture in plain language
- The app is a Streamlit script (`dashboard/app.py`) with helper modules: `lib/data.py` (load + validate), `lib/kpi.py` (filters and KPI maths), `lib/sim.py` (scenario model), `lib/charts.py` (Plotly), `lib/fmt.py` (Indian rupee formatting).
- It reads only `dashboard/data/`: aggregated CSV/JSON files copied unchanged from the validated Stage 3/4 outputs, plus two tables built by `src/build_dashboard_data.py`.
- **The cube.** One row per city x week x hour band x experiment group holds sums (orders, GMV, costs, on-time orders, refunds). A filter selects rows and adds them; ratios are computed afterwards (AOV = GMV / orders). Averaging ratios would be wrong.
- **Why a separate repeat table?** Repeat rate counts customers with 2+ orders. A customer can appear in several weeks, so counts per week cannot be added. We pre-count it for every week x hour-band scope the app offers. Customers belong to one city and one group, so those can be added.
- **Simulator.** `night margin = orders x (goods margin + fee - rider - packaging - refund drag) - store-nights x fixed cost`. At default inputs it reproduces the observed −₹6,31,513.43 exactly. It does not model how fee changes affect demand.
- **Integrity gate.** On every start the app verifies checksums, columns, ranges and consistency with Stage 4; if anything is wrong it shows an error and no numbers.

## Code sections to understand
`kpi.filter_cube`, `kpi.kpis`, `kpi.repeat_kpi`; `build_dashboard_data.py` (cube and repeat counts, reconciliation asserts); `sim.simulate`; `data.validate_bundle`; `app.page_city_store` (filters, st.session_state["kpi_selected"]) and `app.page_simulator` (presets via callbacks); `validate_dashboard.py` (independent DuckDB SQL, AppTest driving the real widgets).

## Likely interviewer questions
**1. Why can't repeat rate come from the same table as GMV?** GMV is a sum, so partial sums add up. Repeat rate is a count of customers with two or more orders; a customer ordering in weeks 10 and 12 appears in both weeks, so adding weekly counts double-counts. I pre-count it for each scope instead.
**2. How do you know the filters give the right numbers?** I drove the real app through 10 filter combinations with a test harness and compared every KPI, including repeat rate, with a separate SQL calculation on the row-level data. I also test empty scopes (night before launch) and corrupted data.
**3. What does the simulator predict?** Nothing about demand. It is arithmetic: change volume, fee or fixed cost and see the margin. The only demand evidence is the experiment at ₹0 and ₹25, which the presets use. Everything is labelled projection.
**4. How do you make sure no sensitive data is published?** The app only ever sees aggregated files; tests scan the bundle, the code and everything rendered for customer/order/rider ids and run the app from a copy with only the dashboard folder.
**5. What if the data file is wrong or missing?** The app refuses and explains what is wrong; tests cover a missing file, missing column, negative values, tampering, an injected id and an inconsistent cube.
**6. Why compare experiment groups on variable margin?** The ₹2,300 store cost is shared by both groups, so allocating it to orders would mix the groups' volumes; the experiment analysis uses variable margin and the explorer warns when one group is selected.
